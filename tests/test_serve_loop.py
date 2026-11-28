import asyncio
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MODEL_NAME", "gemini-2.5-flash")
os.environ.setdefault("OPENAI_API_KEY", "test-key")
sys.path.insert(0, str(Path(__file__).parent.parent))

import serve


class DummySession:
    async def log(self, text):
        pass

    async def read_file(self, path):
        return b"\x89PNG\r\n\x1a\nfake"

    async def exec(self, command):
        return {"exit_code": 0, "output": "ok"}


def test_parallel_image_calls_keep_tools_contiguous():
    async def _run():
        session = DummySession()
        calls = [
            {"id": "c1", "function": {"name": "read_file", "arguments": json.dumps({"path": "input/A-101.png"})}},
            {"id": "c2", "function": {"name": "read_file", "arguments": json.dumps({"path": "input/M-101.png"})}},
            {"id": "c3", "function": {"name": "bash", "arguments": json.dumps({"command": "ls"})}},
        ]
        results = await asyncio.gather(*(serve._execute_call(session, c) for c in calls))
        messages = []
        all_images = []
        for tool_msg, img_blocks in results:
            messages.append(tool_msg)
            all_images.extend(img_blocks)
        if all_images:
            messages.append({"role": "user", "content": all_images})

        assert [m["role"] for m in messages] == ["tool", "tool", "tool", "user"]
        assert len(messages[3]["content"]) == 4  # 2 text + 2 image_url

    asyncio.run(_run())


def test_shorten_compacts_images_fallback():
    async def _run():
        session = DummySession()
        messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": [
                {"type": "text", "text": "sheet 1"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
            ]},
        ]
        changed = await serve.shorten(session, messages)
        assert changed is True
        assert all(b["type"] == "text" for b in messages[1]["content"])

    asyncio.run(_run())


def test_system_prompt_formats_cleanly():
    rendered = serve.SYSTEM.format(workdir="/app/files/test")
    assert "/app/files/test" in rendered
    assert '{"is_metric": True, "raw": "MILLIMETERS"}' in rendered


def test_compact_tool_calls_shrinks_large_write_file():
    big_code = "x = 1\n" * 400
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "go"},
        {"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "write_file", "arguments": json.dumps({"path": "output/solution.py", "content": big_code})}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "wrote 2400 bytes"},
        {"role": "assistant", "content": "next"},
        {"role": "user", "content": "ok"},
        {"role": "assistant", "content": "done"},
        {"role": "user", "content": "verify"},
    ]
    serve.compact_history(messages)
    args = json.loads(messages[2]["tool_calls"][0]["function"]["arguments"])
    assert len(args["content"]) < 600
    assert "compacted" in args["content"]


def test_compact_history_caps_total_bytes():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
    ]
    for i in range(140):
        messages.append({"role": "assistant", "tool_calls": [{"id": f"c{i}", "function": {"name": "bash", "arguments": json.dumps({"command": "echo " + ("x" * 1800)})}}]})
        messages.append({"role": "tool", "tool_call_id": f"c{i}", "content": "ok " + ("y" * 500)})
    serve.compact_history(messages)
    assert len(json.dumps(messages)) <= 240000
    assert len(messages) >= 14
    assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
    assert messages[2]["role"] == "assistant"


def test_compact_history_never_orphans_parallel_tools():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
        {"role": "assistant", "tool_calls": [{"id": f"c{i}", "function": {"name": "read_file", "arguments": "{}"}} for i in range(7)]},
        *[{"role": "tool", "tool_call_id": f"c{i}", "content": "ok"} for i in range(7)],
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + ("A" * 100000)}}]},
    ]
    serve.compact_history(messages)
    assert messages[2]["role"] == "assistant"
    assert all(m["role"] == "tool" for m in messages[3:10])


def test_crop_image_tool_registered_and_ocr_safe():
    names = [t["function"]["name"] for t in serve.TOOLS]
    assert "crop_image" in names
    assert serve._extract_ocr_text(b"not-an-image") == ""


if __name__ == "__main__":
    test_system_prompt_formats_cleanly()
    test_parallel_image_calls_keep_tools_contiguous()
    test_shorten_compacts_images_fallback()
    test_compact_tool_calls_shrinks_large_write_file()
    test_compact_history_caps_total_bytes()
    test_compact_history_never_orphans_parallel_tools()
    test_crop_image_tool_registered_and_ocr_safe()
    print("SERVE LOOP TESTS PASSED")
