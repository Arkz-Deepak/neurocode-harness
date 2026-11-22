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

"""NeuroCode symbolic slicing and AST validation utilities for PLE harness."""

import ast
import os
import sys
import tempfile
from pathlib import Path

# Ensure neurocode_engine is in sys.path
HARNESS_DIR = Path(__file__).resolve().parent
if str(HARNESS_DIR) not in sys.path:
    sys.path.insert(0, str(HARNESS_DIR))

try:
    from neurocode_engine.graph.builder import RepoGraphBuilder
    from neurocode_engine.graph.slicer import CodeGraphSlicer
    NEUROCODE_AVAILABLE = True
except Exception as e:
    NEUROCODE_AVAILABLE = False
    _IMPORT_ERROR = str(e)


def slice_code_context(file_content: str, file_path: str, focus_symbol: str = "", token_budget: int = 1200) -> str:
    """Uses NeuroCode to build in-memory CPG and return bounded knapsack-sliced AST context.
    
    Args:
        file_content: Raw source code string.
        file_path: Relative or absolute path of the file.
        focus_symbol: Target function, class, or variable name to center the reachability closure around.
        token_budget: Maximum token budget (defaults to 1200).
        
    Returns:
        Bounded markdown context containing only high-relevance AST subtrees.
    """
    if not NEUROCODE_AVAILABLE:
        return f"[NeuroCode slice fallback: {_IMPORT_ERROR}]\n{file_content[:3000]}"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        target_file = tmp_path / Path(file_path).name
        target_file.write_text(file_content, encoding="utf-8")

        try:
            builder = RepoGraphBuilder(tmp_path)
            graph = builder.build()
            slicer = CodeGraphSlicer(graph)

            # If a focus symbol is requested, slice around it; otherwise pick entrypoint/largest definition
            seeds = [focus_symbol] if focus_symbol else []
            slice_result = slicer.slice(seeds=seeds, token_budget=token_budget)
            
            if slice_result and slice_result.get("content"):
                return (
                    f"# NEUROCODE AST SLICE (Budget: {token_budget} tokens)\n"
                    f"# Target: {file_path} | Focus: {focus_symbol or 'auto'}\n"
                    f"```python\n{slice_result['content']}\n```"
                )
        except Exception as exc:
            pass

    # Safe fallback if slicing hits an edge case
    lines = file_content.splitlines()
    if len(lines) <= 60:
        return file_content
    return "\n".join(lines[:35]) + f"\n\n[... {len(lines) - 50} lines omitted by NeuroCode ...]\n\n" + "\n".join(lines[-15:])


def validate_python_syntax(code_string: str) -> dict:
    """Deterministically validates Python syntax and AST integrity before execution.
    
    Returns:
        Dictionary with 'valid' (bool), 'error' (str or None), and 'ast_nodes' count.
    """
    try:
        parsed = ast.parse(code_string)
        node_count = sum(1 for _ in ast.walk(parsed))
        return {
            "valid": True,
            "error": None,
            "ast_nodes": node_count,
            "message": f"Syntax valid: successfully compiled AST with {node_count} nodes."
        }
    except SyntaxError as e:
        return {
            "valid": False,
            "error": f"SyntaxError: {e.msg} at line {e.lineno}, column {e.offset}",
            "line": e.lineno,
            "message": f"Pre-flight check FAILED: SyntaxError at line {e.lineno}: {e.text.strip() if e.text else ''}"
        }
    except Exception as e:
        return {
            "valid": False,
            "error": str(e),
            "message": f"Pre-flight check FAILED: {str(e)}"
        }
