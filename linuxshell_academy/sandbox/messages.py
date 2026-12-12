"""English fallback messages used when the sandbox runs without translations.

The application always passes the active :class:`~linuxshell_academy.i18n.Translator`;
this table keeps the sandbox usable stand-alone (tests, CLI experiments).
"""

from __future__ import annotations

import string

_FALLBACKS: dict[str, str] = {
    "sandbox.errors.command_not_found": "{name}: command not found",
    "sandbox.errors.generic": "{cmd}: {path}: error",
    "sandbox.errors.omitting_directory": "{cmd}: -r not specified; omitting directory '{path}'",
    "sandbox.errors.invalid_mode": "{cmd}: invalid mode '{mode}'",
    "sandbox.errors.invalid_user": "{cmd}: invalid user '{user}'",
    "sandbox.errors.operation_not_permitted": "{cmd}: changing permissions of '{path}': Operation not permitted",
    "sandbox.errors.hardlinks_not_simulated": "ln: hard links are not simulated here — use `ln -s` for a symbolic link",
    "sandbox.syntax.command_substitution_not_supported": "bash: command substitution $(...) is not simulated here",
    "sandbox.blocked.title": "Blocked: {title}",
    "sandbox.blocked.safer": "Safer: {advice}",
    "safety.blocked.title": "Blocked: {title}",
    "safety.blocked.safer": "Safer: {advice}",
    "sandbox.errors.no_such_file": "{cmd}: {path}: No such file or directory",
    "sandbox.errors.not_a_directory": "{cmd}: {path}: Not a directory",
    "sandbox.errors.is_a_directory": "{cmd}: {path}: Is a directory",
    "sandbox.errors.permission_denied": "{cmd}: {path}: Permission denied",
    "sandbox.errors.read_only": "{cmd}: {path}: Read-only file system",
    "sandbox.errors.exists": "{cmd}: cannot create '{path}': File exists",
    "sandbox.errors.not_empty": "{cmd}: failed to remove '{path}': Directory not empty",
    "sandbox.errors.invalid_option": "{cmd}: invalid option -- '{option}'",
    "sandbox.errors.missing_operand": "{cmd}: missing operand",
    "sandbox.errors.target_is_not_directory": "{cmd}: target '{path}' is not a directory",
    "sandbox.errors.same_file": "{cmd}: '{path}' and '{target}' are the same file",
    "sandbox.syntax.unterminated_single_quote": "bash: unexpected EOF while looking for matching `''",
    "sandbox.syntax.unterminated_double_quote": 'bash: unexpected EOF while looking for matching `"\'',
    "sandbox.syntax.trailing_backslash": "bash: syntax error: unexpected end of line",
    "sandbox.syntax.empty_pipeline": "bash: syntax error near unexpected token `|'",
    "sandbox.syntax.empty_command": "bash: syntax error: empty command",
    "sandbox.syntax.missing_redirect_target": "bash: syntax error near unexpected token `newline'",
    "sandbox.syntax.background_not_supported": "bash: background jobs are not simulated in this practice environment",
    "sandbox.syntax.unexpected_operator": "bash: syntax error near unexpected token `{op}'",
    "sandbox.unavailable.command": "{name}: not available in the practice environment. {hint}",
    "sandbox.unavailable.generic": "Run it later in a real terminal — this practice environment only simulates the commands used in the lessons.",
    "sandbox.unavailable.htop": "htop is an interactive process viewer; the lessons simulate its output.",
    "sandbox.unavailable.top": "top is interactive; the lessons show a simulated snapshot.",
    "sandbox.unavailable.vim": "vim is a full-screen editor; the lessons simulate it and recommend practising in a real terminal.",
    "sandbox.unavailable.nano": "nano is a full-screen editor; the lessons simulate it and recommend practising in a real terminal.",
    "sandbox.unavailable.ssh": "ssh needs a network connection; this app is fully offline.",
    "sandbox.unavailable.git": "git is not part of the MVP practice environment.",
    "sandbox.unavailable.ping": "ping needs network access; this app is fully offline.",
    "sandbox.unavailable.curl": "curl needs network access; this app is fully offline.",
    "sandbox.unavailable.wget": "wget needs network access; this app is fully offline.",
    "sandbox.sudo.refused": "sudo: no root privileges in the practice environment",
    "sandbox.sudo.explanation": "This environment deliberately has no root access. Read the lesson 'Why sudo is dangerous' to learn what sudo does and where the risk lies.",
    "sandbox.pacman.simulated": "(simulated pacman)",
    "sandbox.less.hint": "(simulated pager — scroll the output, or run `less` in a real terminal)",
    "sandbox.clear.unsupported": "clear: handled by the practice panel",
}


def fallback_message(key: str, /, **params: object) -> str:
    """Return the English fallback for ``key`` formatted with ``params``."""
    template = _FALLBACKS.get(key)
    if template is None:
        return f"⟨{key}⟩"
    if not params:
        return template
    try:
        return string.Formatter().vformat(template, (), params)
    except (KeyError, IndexError, ValueError):
        return template


def has_fallback(key: str) -> bool:
    return key in _FALLBACKS
