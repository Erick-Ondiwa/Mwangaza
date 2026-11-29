import argparse
import json
import random
import time
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForMultimodalLM, AutoTokenizer, BitsAndBytesConfig


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
import sys

sys.path.insert(0, str(BACKEND_DIR))

from app.assistant_tools import ASSISTANT_SYSTEM_PROMPT, ASSISTANT_TOOLS  # noqa: E402


def load_records(path: Path) -> list[dict]:
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if not records:
        raise ValueError(f"No training examples found in {path}.")
    return records


def render_example(tokenizer, record: dict, max_length: int) -> dict:
    messages = [
        {"role": "system", "content": ASSISTANT_SYSTEM_PROMPT},
        {"role": "user", "content": record["question"]},
    ]
    assistant_call = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": "call_train",
                "type": "function",
                "function": {
                    "name": record["tool"],
                    "arguments": record["arguments"],
                },
            }
        ],
    }
    common = {
        "tools": ASSISTANT_TOOLS,
        "enable_thinking": False,
    }
    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        **common,
    )
    full = tokenizer.apply_chat_template(
        messages + [assistant_call],
        tokenize=False,
        add_generation_prompt=False,
        **common,
    )
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    full_ids = tokenizer(full, add_special_tokens=False)["input_ids"]
    prefix_length = 0
    for prompt_token, full_token in zip(prompt_ids, full_ids):
        if prompt_token != full_token:
            break
        prefix_length += 1
    if prefix_length < min(len(prompt_ids), 8):
        raise ValueError("The model chat template did not preserve the prompt prefix for tool-call training.")
    full_ids = full_ids[:max_length]
    if prefix_length >= len(full_ids):
        raise ValueError("The sequence limit leaves no target tokens to train on.")
    return {
        "input_ids": torch.tensor(full_ids, dtype=torch.long),
        "labels": torch.tensor(
            [-100] * min(prefix_length, len(full_ids)) + full_ids[prefix_length:],
            dtype=torch.long,
        ),
    }


def move_inputs(batch: dict, device: torch.device) -> dict:
    return {key: value.unsqueeze(0).to(device) for key, value in batch.items()}


def evaluate_loss(model, records: list[dict], tokenizer, max_length: int, device: torch.device) -> float:
    model.eval()
    losses = []
    with torch.no_grad():
        for record in records:
            batch = move_inputs(render_example(tokenizer, record, max_length), device)
            losses.append(float(model(**batch).loss.detach().cpu()))
    model.train()
    return sum(losses) / len(losses)


def evaluate_tool_calls(
    model,
    records: list[dict],
    tokenizer,
    device: torch.device,
    max_examples: int,
) -> dict:
    by_tool = {}
    for record in records:
        by_tool.setdefault(record["tool"], []).append(record)
    chosen = []
    for tool_records in by_tool.values():
        chosen.extend(tool_records[: max(1, max_examples // max(1, len(by_tool)))])
    chosen = chosen[:max_examples]
    results = []
    model.eval()
    for record in chosen:
        messages = [
            {"role": "system", "content": ASSISTANT_SYSTEM_PROMPT},
            {"role": "user", "content": record["question"]},
        ]
        inputs = tokenizer.apply_chat_template(
            messages,
            tools=ASSISTANT_TOOLS,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
            add_generation_prompt=True,
            enable_thinking=False,
        )
        inputs = {key: value.to(device) for key, value in inputs.items()}
        prompt_length = inputs["input_ids"].shape[-1]
        with torch.no_grad():
            generated = model.generate(
                **inputs,
                max_new_tokens=128,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        response = tokenizer.decode(
            generated[0][prompt_length:],
            skip_special_tokens=False,
        )
        results.append(
            {
                "expected_tool": record["tool"],
                "matched": record["tool"] in response,
                "response": response,
            }
        )
    model.train()
    return {
        "evaluated": len(results),
        "correct": sum(result["matched"] for result in results),
        "accuracy": (
            sum(result["matched"] for result in results) / len(results) if results else 0
        ),
        "examples": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="QLoRA-finetune Gemma 4 E2B for approved tool routing.")
    parser.add_argument("--model", default="google/gemma-4-E2B-it")
    parser.add_argument(
        "--train-file",
        type=Path,
        default=ROOT_DIR / "data" / "training" / "gemma4_tool_train.jsonl",
    )
    parser.add_argument(
        "--validation-file",
        type=Path,
        default=ROOT_DIR / "data" / "training" / "gemma4_tool_validation.jsonl",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT_DIR / "data" / "models" / "gemma4-e2b-saccolora",
    )
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--gradient-accumulation", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=0.0001)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this 4-bit Gemma fine-tuning run.")
    if args.epochs < 1 or args.max_length < 128 or args.gradient_accumulation < 1:
        raise ValueError("Training settings are outside supported limits.")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    torch.cuda.init()
    device = torch.device("cuda:0")
    torch.cuda.reset_peak_memory_stats(device)

    train_records = load_records(args.train_file)
    validation_records = load_records(args.validation_file)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    tokenizer.padding_side = "right"

    compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quantization = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=compute_dtype,
        bnb_4bit_use_double_quant=True,
    )
    model = AutoModelForMultimodalLM.from_pretrained(
        args.model,
        quantization_config=quantization,
        dtype=compute_dtype,
        device_map={"": 0},
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(
        model,
        use_gradient_checkpointing=True,
        activation_checkpointing_kwargs={"use_reentrant": False},
    )
    projection_suffixes = (
        ".self_attn.q_proj",
        ".self_attn.k_proj",
        ".self_attn.v_proj",
        ".self_attn.o_proj",
        ".mlp.gate_proj",
        ".mlp.up_proj",
        ".mlp.down_proj",
    )
    target_modules = [
        name
        for name, _ in model.named_modules()
        if "language_model.layers." in name
        and name.endswith(projection_suffixes)
    ]
    if not target_modules:
        raise RuntimeError("No supported Gemma 4 language-model projection modules were found.")
    model = get_peft_model(
        model,
        LoraConfig(
            r=8,
            lora_alpha=16,
            lora_dropout=0.05,
            bias="none",
            target_modules=target_modules,
            task_type="CAUSAL_LM",
        ),
    )
    model.print_trainable_parameters()

    train_batches = [
        render_example(tokenizer, record, args.max_length) for record in train_records
    ]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    optimizer = torch.optim.AdamW(
        [parameter for parameter in model.parameters() if parameter.requires_grad],
        lr=args.learning_rate,
    )
    model.train()
    started_at = time.time()
    step_count = 0
    epoch_losses = []
    for epoch in range(args.epochs):
        random.shuffle(train_batches)
        losses = []
        for group_start in range(0, len(train_batches), args.gradient_accumulation):
            batch_group = train_batches[
                group_start : group_start + args.gradient_accumulation
            ]
            optimizer.zero_grad(set_to_none=True)
            for batch in batch_group:
                batch = move_inputs(batch, device)
                loss = model(**batch).loss
                losses.append(float(loss.detach().cpu()))
                (loss / len(batch_group)).backward()
            torch.nn.utils.clip_grad_norm_(
                [parameter for parameter in model.parameters() if parameter.requires_grad],
                max_norm=1.0,
            )
            optimizer.step()
            step_count += 1
            if step_count % 5 == 0 or group_start + len(batch_group) == len(train_batches):
                print(
                    json.dumps(
                        {
                            "epoch": epoch + 1,
                            "processed_examples": min(
                                group_start + len(batch_group), len(train_batches)
                            ),
                            "total_examples": len(train_batches),
                            "optimizer_steps": step_count,
                        }
                    ),
                    flush=True,
                )
        epoch_losses.append(sum(losses) / len(losses))
        validation_loss = evaluate_loss(
            model, validation_records, tokenizer, args.max_length, device
        )
        model.save_pretrained(args.output_dir, safe_serialization=True)
        tokenizer.save_pretrained(args.output_dir)
        print(
            json.dumps(
                {
                    "epoch": epoch + 1,
                    "training_loss": epoch_losses[-1],
                    "validation_loss": validation_loss,
                    "optimizer_steps": step_count,
                    "adapter_dir": str(args.output_dir),
                }
            ),
            flush=True,
        )

    heldout = evaluate_tool_calls(
        model,
        validation_records,
        tokenizer,
        device,
        max_examples=20,
    )
    report = {
        "base_model": args.model,
        "method": "4-bit NF4 QLoRA",
        "training_examples": len(train_records),
        "validation_examples": len(validation_records),
        "epochs": args.epochs,
        "max_length": args.max_length,
        "gradient_accumulation": args.gradient_accumulation,
        "learning_rate": args.learning_rate,
        "epoch_training_loss": epoch_losses,
        "final_validation_loss": evaluate_loss(
            model, validation_records, tokenizer, args.max_length, device
        ),
        "heldout_tool_call_evaluation": heldout,
        "cuda_device": torch.cuda.get_device_name(device),
        "peak_cuda_reserved_mb": round(torch.cuda.max_memory_reserved(device) / 1024**2, 1),
        "peak_cuda_allocated_mb": round(torch.cuda.max_memory_allocated(device) / 1024**2, 1),
        "elapsed_seconds": round(time.time() - started_at, 1),
    }
    (args.output_dir / "training_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "adapter_dir": str(args.output_dir),
                "heldout_tool_call_accuracy": heldout["accuracy"],
                "peak_cuda_reserved_mb": report["peak_cuda_reserved_mb"],
                "elapsed_seconds": report["elapsed_seconds"],
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
