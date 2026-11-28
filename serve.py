# Copyright 2026 Google LLC & Deepak R.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""NeuroCode-Enhanced Multimodal Engineering Harness for Physical-Engineering's Last Exam (PLE).

Features:
1. Multimodal Drawing Vision: Translates image drawing reads (.png/.jpg) into native image_url vision blocks.
2. Heterogeneous Code Property Graph (CPG) AST reachability slicing (Tree-sitter + NetworkX).
3. Proactive Trajectory Compaction for massive context/token cost reduction.
4. Anti-Early-Exit Guardrail: Enforces tool execution and verifies deliverable replacement before ending.
5. Deterministic Pre-flight Syntax & Deliverable Validation.
"""

import asyncio
import base64
import io
import json
import os
import re
import sys

import openai
import taskbridge
import neurocode_tools

MODEL = os.environ["MODEL_NAME"]
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
WRAP_UP_SEC = 240
WRAP_UP = {
    "role": "user",
    "content": "Time is almost up. Ensure all required deliverable files are written to their declared paths, and reply with your final engineering summary.",
}
RESULT_CHARS = 16_000
RETRY_WAITS = (5, 15, 30, 60, 120, 120)
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CUT_KEEP = 800
MAX_NUDGES = 5
MAX_TURNS = 80
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
CACHE_MARK = "claude" in MODEL.lower()


async def _log(session, msg):
    print(f"[serve] {msg}", flush=True)
    await session.log(msg)

def _make_client():
    return openai.AsyncOpenAI(
        max_retries=0,
        timeout=openai.Timeout(120.0, connect=15.0),
    )

SYSTEM = """You are an expert licensed Professional Engineer (PE) and BIM Coordinator solving a real-world physical engineering task \
in a Linux container with no internet access. Your bash commands run in {workdir}.

HOW THIS HARNESS WORKS WITH YOU (READ CAREFULLY):
- What the harness does automatically for you:
  1. When you call 'read_file' on any drawing (.png/.jpg), the harness renders the image AND runs OCR to extract small-font tables/callouts into the tool reply.
  2. When you call 'crop_image', the harness zooms into any percentage box (x0_pct..x1_pct, y0_pct..y1_pct) of a drawing and runs high-res OCR on that region.
  3. Before letting you finish, the harness automatically checks for unreplaced stubs, unexecuted deliverable scripts, and IFC4 EXPRESS errors.
- What YOUR part is (follow these 3 steps):
  Step 1 (Inspect & Clarify): First run 'bash' to list workspace files, then call 'read_file' on drawings (2-3 sheets per turn). If any table, schedule, or dimension looks tiny or ambiguous, call 'crop_image' on that region and explicitly state what you resolved before coding.
  Step 2 (Extract Specs -> Compute -> Write): Save extracted schedule/contract specs (exact IFC classes, PredefinedType, ObjectType, Pset_* keys, dimensions, coordinates) to /tmp/specs.json so nothing is lost. Always compute geometry/physics in Python (never estimate in prose). Never substitute 'IfcBuildingElementProxy' when a schedule specifies a concrete IFC class. Write complete deliverables via 'write_file' (never leave stubs).
  Step 3 (Execute & Verify): Compile, run, and validate deliverables via 'bash' until 0 errors before giving your final engineering summary.

CORE OPERATIONAL MANDATES:
1. TOKEN EFFICIENCY: Use 'neurocode_slice' to inspect relevant parts of large source files instead of dumping thousands of lines into context.
2. PRE-FLIGHT VERIFICATION: Write scripts with 'write_file' and immediately compile and run them via 'bash' (e.g., 'python3 -m py_compile output/solution.py && python3 output/solution.py'). Use 'neurocode_validate' only for short snippets, never duplicating full multi-KB scripts.
3. IFC & BIM MODELING MANDATES (CRITICAL):
- Use this exact 'ifcopenshell.api.run' boilerplate (do NOT waste turns reading site-packages/ifcopenshell/api/*.py):
  from ifcopenshell.api import run
  m = run("project.create_file", version="IFC4")
  proj = run("root.create_entity", m, ifc_class="IfcProject", name="DC")
  run("unit.assign_unit", m, length={{"is_metric": True, "raw": "MILLIMETERS"}})
  ctx = run("context.add_context", m, context_type="Model")
  body = run("context.add_context", m, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)
  # Site/Building/Storey via run("root.create_entity", ...) + run("aggregate.assign_object", m, relating_object=..., products=[...])
  # Elements via run("root.create_entity", ...) + run("spatial.assign_container", m, relating_structure=storey, products=[...])
  # Property sets: pset = run("pset.add_pset", m, product=ent, name="..."); run("pset.edit_pset", m, pset=pset, properties={{"k": v}})
- If calling 'model.create_entity' directly, EVERY IfcRoot entity MUST have GlobalId=ifcopenshell.guid.new() and IfcGeometricRepresentationContext MUST have WorldCoordinateSystem.
- Project length units are millimetres, but placement matrix translations are in metres!
- The deliverable script (e.g. output/solution.py) must run headless in under 300s, take sys.argv[1] (defaulting to output/model.ifc), and write the model.
- Always run pre-submission validation in bash before finishing and fix ALL errors until Errors == 0 (never stop with >0 validation errors):
  python3 -c "import ifcopenshell, ifcopenshell.validate; m=ifcopenshell.open('output/model.ifc'); l=ifcopenshell.validate.json_logger(); ifcopenshell.validate.validate(m, l, express_rules=True); print('Errors:', len(l.statements), l.statements[:5])"
4. BATCH TOOL CALLS: Batch 2-3 independent 'read_file' (drawing sheets) or 'bash' calls per turn to minimize round-trips without overloading a single request.

When all deliverables have been written and verified, provide a concise engineering summary of the deliverables, \
their paths, and how hard constraints were satisfied."""


def tool(name, description, **params):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {k: {"type": v} for k, v in params.items()},
                "required": list(params),
            },
        },
    }


TOOLS = [
    tool(
        "bash",
        "Run a bash command (120s limit) in the task container. Use for running Python solvers, inspecting files, and checking deliverables.",
        command="string",
    ),
    tool(
        "read_file",
        "Read a file from the task container. When reading .png/.jpg engineering drawings, the drawing is rendered AND OCR text is extracted automatically.",
        path="string",
    ),
    tool(
        "crop_image",
        "Zoom into a percentage region (0-100) of a .png/.jpg drawing sheet to read dense schedules/tables clearly with high-res OCR.",
        path="string",
        x0_pct="number",
        y0_pct="number",
        x1_pct="number",
        y1_pct="number",
    ),
    tool(
        "neurocode_slice",
        "Extract a token-bounded (<=1200 tokens) AST slice around a specific function, class, or symbol using NeuroCode CPG.",
        path="string",
        focus_symbol="string",
    ),
    tool(
        "write_file",
        "Create or overwrite a file in the task container. Use this to write your complete deliverable code.",
        path="string",
        content="string",
    ),
    tool(
        "neurocode_validate",
        "Deterministically test if Python code has valid syntax and compiles before writing it to a deliverable.",
        code="string",
    ),
]


def clip(text):
    if len(text) <= RESULT_CHARS:
        return text
    half = RESULT_CHARS // 2
    return (
        f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters clipped by NeuroCode ...]\n{text[-half:]}"
    )


def marked(messages):
    if not CACHE_MARK:
        return messages
    out = list(messages)
    for i in {0, len(out) - 1}:
        m, content = out[i], out[i].get("content")
        if isinstance(content, str) and content:
            out[i] = {
                **m,
                "content": [{
                    "type": "text",
                    "text": content,
                    "cache_control": {"type": "ephemeral"},
                }],
            }
        else:
            out[i] = {**m, "cache_control": {"type": "ephemeral"}}
    return out


async def run_tool(session, fn):
    name = fn["name"]
    try:
        args = json.loads(fn["arguments"] or "{}")
        if not isinstance(args, dict):
            raise TypeError("not a JSON object")
        fn["arguments"] = json.dumps(args, allow_nan=False)
    except (TypeError, ValueError) as exc:
        fn["arguments"] = "{}"
        return f"error: invalid JSON arguments ({exc})"

    try:
        if name == "bash":
            result = await session.exec(args["command"])
            return clip(f"exit code {result['exit_code']}\n{result['output']}")
        
        if name == "read_file":
            raw = await session.read_file(args["path"])
            return clip(raw.decode("utf-8", "replace"))

        if name == "neurocode_slice":
            raw = (await session.read_file(args["path"])).decode("utf-8", "replace")
            focus = args.get("focus_symbol", "")
            return neurocode_tools.slice_code_context(raw, args["path"], focus_symbol=focus)

        if name == "write_file":
            n_bytes = await session.write_file(args["path"], args["content"])
            return f"wrote {n_bytes} bytes to {args['path']}"

        if name == "neurocode_validate":
            val_res = neurocode_tools.validate_python_syntax(args["code"])
            return json.dumps(val_res)

        return f"error: unknown tool '{name}'"
    except (taskbridge.TaskError, KeyError, ValueError) as exc:
        return f"error: {type(exc).__name__}: {exc}"


def _compact_tool_calls(msg):
    """Shrinks oversized write_file/neurocode_validate arguments in older assistant turns."""
    changed = False
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        if fn.get("name") in ("write_file", "neurocode_validate") and len(fn.get("arguments") or "") > 2000:
            try:
                args = json.loads(fn["arguments"])
                for key in ("content", "code"):
                    if isinstance(args.get(key), str) and len(args[key]) > 1500:
                        args[key] = args[key][:400] + "\n# [NeuroCode: earlier script compacted]"
                        changed = True
                if changed:
                    fn["arguments"] = json.dumps(args)
            except Exception:
                pass
    return changed


def _drop_oldest_turn(messages):
    """Drops the oldest complete assistant+tool(+user) turn group after messages[:2], never splitting a tool_calls block."""
    if len(messages) <= 6:
        return False
    start = 2
    while start < len(messages) and messages[start].get("role") != "assistant":
        start += 1
    if start >= len(messages):
        return False
    end = start + 1
    while end < len(messages) and messages[end].get("role") in ("tool", "user"):
        end += 1
    # Never drop the latest/active turn (when end reaches the end of messages)
    if end >= len(messages) or (len(messages) - (end - start)) < 4:
        return False
    del messages[start:end]
    return True


def compact_history(messages):
    """Proactively compacts older tool results, large code args, drawing images, and excess turns."""
    if len(messages) <= 6:
        return messages

    for idx in range(2, len(messages) - 4):
        msg = messages[idx]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            _compact_tool_calls(msg)
        elif msg.get("role") == "tool":
            content = msg.get("content", "")
            if isinstance(content, str) and len(content) > 600 and "exit code 0" in content:
                first_line = content.splitlines()[0] if content else ""
                msg["content"] = f"{first_line}\n[NeuroCode: older output pruned to save tokens. Status: OK]"
            elif isinstance(content, str) and len(content) > 1000 and "NEUROCODE AST SLICE" in content:
                msg["content"] = content[:300] + "\n[NeuroCode slice archived]"
        elif msg.get("role") == "user" and isinstance(msg.get("content"), list) and idx < len(messages) - 8:
            if any(isinstance(b, dict) and b.get("type") == "image_url" for b in msg["content"]):
                msg["content"] = [
                    {"type": "text", "text": "[Earlier drawing image compacted after analysis]"}
                    if isinstance(b, dict) and b.get("type") == "image_url" else b
                    for b in msg["content"]
                ]

    while len(json.dumps(messages)) > 80000 and _drop_oldest_turn(messages):
        pass

    return messages


async def recover(session, messages, exc, waits, until):
    status = getattr(exc, "status_code", None)
    if status == 400 and CONTEXT_FULL.search(str(exc)):
        return await shorten(session, messages)
    wait = next(waits, None)
    if wait is None or not (status is None or status in (408, 409, 429) or status >= 500):
        return False
    if status in (408, 429):
        await shorten(session, messages)
        resp = getattr(exc, "response", None)
        ra = resp.headers.get("retry-after") if resp and getattr(resp, "headers", None) else None
        if ra:
            try:
                wait = max(wait, min(float(ra), 90.0))
            except ValueError:
                pass
    left = session.time_left()
    if left is not None and left > until:
        wait = min(wait, left - until)
    await _log(session, f"Model call failed ({str(exc)[:150]}); retrying in {wait:.0f}s")
    await asyncio.sleep(wait)
    return True


async def shorten(session, messages):
    long = [n for n, m in enumerate(messages) if m["role"] == "tool" and isinstance(m.get("content"), str) and len(m.get("content", "")) > 2 * CUT_KEEP]
    if long:
        cut = long[: max(1, len(long) // 2)]
        for n in cut:
            messages[n]["content"] = (
                messages[n]["content"][:CUT_KEEP]
                + "\n[... truncated by NeuroCode context optimizer ...]"
            )
        await _log(session, f"Context pruned: shortened {len(cut)} old tool turns.")
        return True

    # Compact oversized write_file/neurocode_validate args in assistant tool_calls
    compacted_calls = sum(
        1 for m in messages[:-1]
        if m.get("role") == "assistant" and m.get("tool_calls") and _compact_tool_calls(m)
    )
    if compacted_calls:
        await _log(session, f"Context pruned: compacted {compacted_calls} large tool_call payloads.")
        return True

    # Fallback: drop oldest base64 image blocks from earlier turns if context/TPM is still full
    img_msgs = [
        n for n, m in enumerate(messages)
        if m.get("role") == "user" and isinstance(m.get("content"), list)
        and any(isinstance(b, dict) and b.get("type") == "image_url" for b in m["content"])
    ]
    if img_msgs:
        cut_imgs = img_msgs[: max(1, len(img_msgs) // 2)]
        for n in cut_imgs:
            messages[n]["content"] = [
                {"type": "text", "text": "[Earlier drawing image compacted to save context]"}
                if isinstance(b, dict) and b.get("type") == "image_url" else b
                for b in messages[n]["content"]
            ]
        await _log(session, f"Context pruned: compacted {len(cut_imgs)} old image messages.")
        return True

    if _drop_oldest_turn(messages):
        await _log(session, "Context pruned: dropped oldest middle turn group.")
        return True
    return False


_OCR_ENGINE = None


def _get_ocr():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def _extract_ocr_text(img_bytes, max_chars=4000):
    """Extracts readable text from drawing PNG/JPG bytes via RapidOCR (best-effort)."""
    try:
        from PIL import Image
        import numpy as np
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        result, _ = _get_ocr()(np.array(img))
        if not result:
            return ""
        lines = [item[1].strip() for item in result if len(item) >= 2 and item[1] and item[1].strip()]
        text = "\n".join(lines)
        return text[:max_chars] + ("\n[... OCR truncated ...]" if len(text) > max_chars else "")
    except Exception:
        return ""


def _crop_png_bytes(img_bytes, x0_pct, y0_pct, x1_pct, y1_pct):
    """Crops a percentage bounding box and upscales 2x if small for crisp schedule reading."""
    from PIL import Image
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    x0 = max(0, min(w - 1, int(w * float(x0_pct) / 100.0)))
    y0 = max(0, min(h - 1, int(h * float(y0_pct) / 100.0)))
    x1 = max(x0 + 1, min(w, int(w * float(x1_pct) / 100.0)))
    y1 = max(y0 + 1, min(h, int(h * float(y1_pct) / 100.0)))
    cropped = img.crop((x0, y0, x1, y1))
    if max(cropped.width, cropped.height) < 640:
        scale = min(2.0, 1280.0 / max(1, max(cropped.width, cropped.height)))
        cropped = cropped.resize((int(cropped.width * scale), int(cropped.height * scale)), Image.Resampling.LANCZOS)
    elif max(cropped.width, cropped.height) > 1280:
        cropped.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    cropped.save(buf, format="PNG")
    return buf.getvalue()


async def _execute_call(session, call):
    """Executes one tool call, extracting image blocks + OCR separately so tool messages stay contiguous."""
    fn = call["function"]
    name = fn["name"]
    await _log(session, f"{name} {fn['arguments'][:150]}")

    try:
        args = json.loads(fn.get("arguments") or "{}")
    except Exception:
        args = {}

    if name == "crop_image" and isinstance(args, dict):
        try:
            raw_bytes = await session.read_file(args["path"])
            crop_bytes = await asyncio.to_thread(
                _crop_png_bytes,
                raw_bytes,
                args.get("x0_pct", 0),
                args.get("y0_pct", 0),
                args.get("x1_pct", 100),
                args.get("y1_pct", 100),
            )
            ocr_text = await asyncio.to_thread(_extract_ocr_text, crop_bytes)
            b64_str = base64.b64encode(crop_bytes).decode("ascii")
            label = f"{args['path']} [{args.get('x0_pct',0)}-{args.get('x1_pct',100)}%, {args.get('y0_pct',0)}-{args.get('y1_pct',100)}%]"
            tool_content = f"Cropped drawing {label} ({len(crop_bytes)} bytes). Attached visually below."
            if ocr_text:
                tool_content += f"\n[OCR Extracted Text]:\n{ocr_text}"
            tool_msg = {"role": "tool", "tool_call_id": call["id"], "content": tool_content}
            img_blocks = [
                {"type": "text", "text": f"Zoomed Drawing Crop: {label}"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_str}"}},
            ]
            return tool_msg, img_blocks
        except Exception as exc:
            content = f"error cropping image {args.get('path')}: {exc}"
    elif name == "read_file" and isinstance(args, dict) and any(
        args.get("path", "").lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp")
    ):
        try:
            img_bytes = await session.read_file(args["path"])
            ocr_text = await asyncio.to_thread(_extract_ocr_text, img_bytes)
            b64_str = base64.b64encode(img_bytes).decode("ascii")
            ext = args["path"].split(".")[-1].lower()
            mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
            tool_content = f"Loaded drawing sheet '{args['path']}' ({len(img_bytes)} bytes). Attached visually below."
            if ocr_text:
                tool_content += f"\n[OCR Extracted Text]:\n{ocr_text}"
            tool_msg = {
                "role": "tool",
                "tool_call_id": call["id"],
                "content": tool_content,
            }
            img_blocks = [
                {"type": "text", "text": f"Engineering Drawing Sheet: {args['path']}"},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_str}"}},
            ]
            return tool_msg, img_blocks
        except Exception as exc:
            content = f"error loading image {args.get('path')}: {exc}"
    else:
        content = await run_tool(session, fn)

    return {"role": "tool", "tool_call_id": call["id"], "content": content}, []


async def solve(session):
    client = _make_client()
    messages = [
        {"role": "system", "content": SYSTEM.format(workdir=session.workdir)},
        {"role": "user", "content": session.instruction},
    ]
    nudges, head, waits = 0, "", iter(RETRY_WAITS)
    total_tool_calls_executed = 0
    turn_count = 0

    while True:
        turn_count += 1
        left = session.time_left()
        wrap_up = (left is not None and left < WRAP_UP_SEC) or turn_count >= MAX_TURNS
        if wrap_up and messages[-1:] != [WRAP_UP]:
            messages.append(dict(WRAP_UP))

        # Proactively prune old history to maintain minimal token spend
        compact_history(messages)
        print(f"[serve] turn={turn_count} msgs={len(messages)} bytes={len(json.dumps(messages))}", flush=True)

        if turn_count == 1:
            choice = "required"
        elif wrap_up:
            choice = "none"
        else:
            choice = "auto"

        try:
            reply = await asyncio.wait_for(
                client.chat.completions.create(
                    model=MODEL,
                    messages=marked(messages),
                    tools=TOOLS,
                    tool_choice=choice,
                    reasoning_effort=EFFORT,
                    max_completion_tokens=MAX_OUTPUT_TOKENS,
                ),
                None if left is None or wrap_up else left - WRAP_UP_SEC,
            )
        except asyncio.TimeoutError:
            continue
        except openai.APIError as exc:
            if await recover(session, messages, exc, waits, WRAP_UP_SEC):
                await client.close()
                client = _make_client()
                continue
            raise

        waits = iter(RETRY_WAITS)
        if reply.usage:
            details = getattr(reply.usage, "prompt_tokens_details", None)
            await session.usage(
                MODEL,
                reply.usage.prompt_tokens,
                reply.usage.completion_tokens,
                getattr(details, "cached_tokens", 0) or 0,
            )

        message = reply.choices[0].message
        cut = reply.choices[0].finish_reason == "length"
        text = head + (message.content or "")
        if text:
            session.final_message = text

        turn = message.model_dump(exclude_none=True)

        if wrap_up or not message.tool_calls:
            # ANTI-EARLY-EXIT GUARD 1: Insufficient exploration
            if total_tool_calls_executed < 2 and not wrap_up and nudges < MAX_NUDGES:
                nudges += 1
                messages.append(turn)
                messages.append({
                    "role": "user",
                    "content": (
                        "CRITICAL: You have not inspected the workspace or produced the required deliverables yet. "
                        "You must use tools: run 'bash' to inspect /app, use 'read_file' to view drawing sheets, "
                        "and write the final required deliverable files to their exact target path before stopping."
                    ),
                })
                continue

            # ANTI-EARLY-EXIT GUARD 2: Check if any submission stub is still unreplaced
            try:
                check_sol = await session.exec("grep -rl 'submission stub was never replaced' output/ 2>/dev/null")
                if check_sol.get("exit_code") == 0 and nudges < MAX_NUDGES and not wrap_up:
                    stub_files = check_sol.get("output", "").strip()
                    nudges += 1
                    messages.append(turn)
                    messages.append({
                        "role": "user",
                        "content": (
                            f"CRITICAL: The following submission stub(s) were never replaced: {stub_files}. "
                            "You must write your complete deliverable implementation using 'write_file' before finishing."
                        ),
                    })
                    continue
            except Exception:
                pass

            # ANTI-EARLY-EXIT GUARD 2b: If output/solution.py exists but output/model.ifc was never generated, force execution
            try:
                check_run = await session.exec("test -f output/solution.py && test ! -f output/model.ifc")
                if check_run.get("exit_code") == 0 and nudges < MAX_NUDGES and not wrap_up:
                    nudges += 1
                    messages.append(turn)
                    messages.append({
                        "role": "user",
                        "content": (
                            "CRITICAL: output/solution.py exists, but output/model.ifc has not been generated yet. "
                            "Run 'python3 output/solution.py output/model.ifc' via 'bash' and verify it succeeds before finishing."
                        ),
                    })
                    continue
            except Exception:
                pass

            # ANTI-EARLY-EXIT GUARD 3: If an IFC deliverable exists, verify 0 EXPRESS schema errors before exiting
            try:
                check_ifc = await session.exec(
                    "test -f output/model.ifc && python3 -c \""
                    "import ifcopenshell, ifcopenshell.validate; "
                    "m=ifcopenshell.open('output/model.ifc'); "
                    "l=ifcopenshell.validate.json_logger(); "
                    "ifcopenshell.validate.validate(m, l, express_rules=True); "
                    "print('IFC_ERRORS:', len(l.statements)); "
                    "print(l.statements[0] if l.statements else '')\""
                )
                out_ifc = check_ifc.get("output", "")
                if check_ifc.get("exit_code") == 0 and "IFC_ERRORS:" in out_ifc and not wrap_up and nudges < MAX_NUDGES:
                    m_err = re.search(r"IFC_ERRORS:\s*(\d+)", out_ifc)
                    if m_err and int(m_err.group(1)) > 0:
                        nudges += 1
                        messages.append(turn)
                        messages.append({
                            "role": "user",
                            "content": (
                                f"CRITICAL: output/model.ifc still has {m_err.group(1)} IFC4 EXPRESS validation error(s):\n"
                                f"{out_ifc[:600]}\n"
                                "Fix output/solution.py, re-run it to regenerate output/model.ifc, and verify IFC_ERRORS: 0 before finishing."
                            ),
                        })
                        continue
            except Exception:
                pass

            if wrap_up or (message.content and not cut) or nudges >= MAX_NUDGES:
                return session.final_message

            nudges, head = nudges + 1, text
            if message.content:
                messages.append(turn)
            messages.append({
                "role": "user",
                "content": (
                    "Your reply was cut off; continue where it stopped."
                    if cut
                    else "Continue solving the engineering task and finish with your verified deliverables."
                ),
            })
            continue

        nudges, head = 0, ""
        messages.append(turn)

        results = await asyncio.gather(
            *(_execute_call(session, call) for call in turn["tool_calls"])
        )
        all_image_blocks = []
        for tool_msg, img_blocks in results:
            messages.append(tool_msg)
            all_image_blocks.extend(img_blocks)
            total_tool_calls_executed += 1
        if all_image_blocks:
            messages.append({"role": "user", "content": all_image_blocks})

        if left is not None:
            time_str = f"[{int(session.time_left() // 60)} minutes left]"
            last_content = messages[-1].get("content")
            if isinstance(last_content, str):
                messages[-1]["content"] += f"\n{time_str}"
            elif isinstance(last_content, list):
                messages[-1]["content"].append({"type": "text", "text": time_str})


if __name__ == "__main__":
    taskbridge.run(solve)
