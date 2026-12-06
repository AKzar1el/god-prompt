import argparse
import os
import stat
import sys
import tempfile
from pathlib import Path

# Keep generated prompts within the benchmark treatment-prompt read limit.
_MAX_PROMPT_BYTES = 1024 * 1024


def read_prompt(path: Path) -> str:
    with path.open('rb') as stream:
        raw = stream.read(_MAX_PROMPT_BYTES + 1)
    if len(raw) > _MAX_PROMPT_BYTES:
        raise ValueError(f"{path.name} exceeds the prompt size limit")
    # Match the universal newline behavior of text-mode reads.
    return raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


def write_prompt(path: Path, compiled: str) -> None:
    temporary_path = None
    try:
        # Stage beside the destination so replacement stays on the same filesystem.
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', newline='\n', dir=path.parent,
            prefix=f'.{path.name}.', suffix='.tmp', delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(compiled)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name != 'nt' and path.exists():
            os.chmod(temporary_path, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def compile_godprompt():
    root = Path(__file__).parent
    godprompt_path = root / "GodPrompt.md"
    skill_path = root / "SKILL.md"
    protocols_path = root / "references" / "01-PROTOCOLS.md"
    gates_path = root / "references" / "02-GATES.md"
    antipatterns_path = root / "references" / "03-ANTI-PATTERNS.md"
    
    header = (
        "# ============================================================\n"
        "# GODPROMPT — Combined Single-File Version\n"
        "# Paste this entire file into CLAUDE.md or Claude Project Instructions\n"
        "# ============================================================\n\n"
    )
    
    skill = read_prompt(skill_path)
    protocols = read_prompt(protocols_path)
    antipatterns = read_prompt(antipatterns_path)
    gates = read_prompt(gates_path)
        
    # Apply replacements to adapt file-path references to section-based references
    skill_compiled = skill
    skill_compiled = skill_compiled.replace(
        "Read `references/01-PROTOCOLS.md` for",
        "See the Protocols Reference section below for"
    )
    skill_compiled = skill_compiled.replace(
        "Read `references/01-PROTOCOLS.md → DEBUG`.",
        "See → Protocols Reference → DEBUG below."
    )
    skill_compiled = skill_compiled.replace(
        "`references/01-PROTOCOLS.md`",
        "See → Protocols Reference"
    )
    skill_compiled = skill_compiled.replace(
        "`references/03-ANTI-PATTERNS.md`",
        "See → Anti-Patterns Reference"
    )
    skill_compiled = skill_compiled.replace(
        "`references/02-GATES.md`",
        "See → Quality Gates Reference"
    )
    
    # Assemble the sections with Markdown horizontal rules (separators)
    sections = [
        skill_compiled.strip(),
        protocols.strip(),
        antipatterns.strip(),
        gates.strip()
    ]
    
    compiled = header + "\n\n---\n\n".join(sections) + "\n"
    if len(compiled.encode('utf-8')) > _MAX_PROMPT_BYTES:
        raise ValueError("GodPrompt.md exceeds the prompt size limit")
    return compiled

def main():
    parser = argparse.ArgumentParser(
        description='Compile GodPrompt.md from its source files.',
        allow_abbrev=False,
    )
    parser.add_argument('--check', action='store_true', help='Verify synchronization without writing.')
    args = parser.parse_args()
    if args.check:
        root = Path(__file__).parent
        godprompt_path = root / "GodPrompt.md"
        existing = read_prompt(godprompt_path)
        compiled = compile_godprompt()
        
        # Clean trailing whitespace per line for comparison
        compiled_clean = "\n".join(line.rstrip() for line in compiled.splitlines())
        existing_clean = "\n".join(line.rstrip() for line in existing.splitlines())
        
        if compiled_clean != existing_clean:
            print("Error: GodPrompt.md is out of sync with source files.")
            sys.exit(1)
        else:
            print("Success: GodPrompt.md is perfectly in sync.")
            sys.exit(0)
    else:
        root = Path(__file__).parent
        godprompt_path = root / "GodPrompt.md"
        compiled = compile_godprompt()
        write_prompt(godprompt_path, compiled)
        print("Successfully compiled GodPrompt.md from source files!")

if __name__ == '__main__':
    main()
