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


if __name__ == "__main__":
    test_system_prompt_formats_cleanly()
    test_parallel_image_calls_keep_tools_contiguous()
    test_shorten_compacts_images_fallback()
    print("SERVE LOOP TESTS PASSED")
