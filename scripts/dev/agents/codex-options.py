"""Use the installed client's syntax without starting a conversation."""
import subprocess


def options(mode, executable='codex'):
    args = [executable] + ([mode] if mode else [])
    help_text = subprocess.check_output(args + ['--help'], text=True, timeout=8,
                                        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    needed = ['--disable', '--sandbox']
    if mode == 'exec':
        needed.extend(['--json', '--skip-git-repo-check'])
    if mode == 'resume':
        needed.append('SESSION_ID')
    if not all(token in help_text for token in needed):
        raise ValueError('Unsupported Codex CLI. Check the installed version and help.')
    flags = ['--disable', 'multi_agent', '--disable', 'multi_agent_v2']
    if '--no-subagents' in help_text:
        flags.append('--no-subagents')
    return flags
