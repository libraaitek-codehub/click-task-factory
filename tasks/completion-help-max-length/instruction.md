# Add help_max_length to shell completion item descriptions in click

The repository in `/app` is the [click](https://github.com/pallets/click) library (version 8.5.1).

## Part 1 - Why this is needed

Maintainers of CLIs with many subcommands or long option help strings want shell completion menus to stay readable. Zsh, fish and PowerShell display each completion's help text beside the candidate, so a long description can flood the terminal or wrap the menu. A per-class character limit with a fixed, predictable ellipsis lets them keep descriptions short without editing every CompletionItem.

## Part 2 - What to build

Add a class attribute `help_max_length` (default None) to ShellComplete. When it is None, completion output is byte-for-byte identical to click 8.5.1. When it is an integer, the help text of each CompletionItem is truncated before the shell-specific formatting and escaping in ZshComplete, FishComplete and PowerShellComplete. Truncation uses a new helper `truncate_text` in formatting.py, which keeps the first limit-3 characters and appends '...'. BashComplete ignores the setting because bash completion never emits help text. Invalid values are rejected with exact error messages when a formatter uses them.

Public interface:

- `def truncate_text(text: str, limit: int) -> str` in `click.formatting.truncate_text` - Returns text unchanged when len(text) <= limit; otherwise returns text[:limit - 3] + '...', so the result has exactly `limit` characters. Raises ValueError('limit must be at least 4') when limit < 4, but only when truncation would be needed (len(text) > limit).
- `help_max_length: int | None = None` in `click.shell_completion.ShellComplete.help_max_length` - Class attribute. None disables truncation. An int enables truncation of CompletionItem.help in ZshComplete, FishComplete and PowerShellComplete format_completion; subclasses may override it.
- `def format_completion(self, item: CompletionItem[str]) -> str` in `click.shell_completion.ZshComplete.format_completion / FishComplete.format_completion / PowerShellComplete.format_completion` - Signatures are unchanged. When help_max_length is set, the help text is validated and truncated before the existing escaping and layout are applied.

## Part 3 - Requirements

Each numbered rule is checked by hidden tests.

1. ShellComplete.help_max_length defaults to None. When it is None, every shell's completion output (bash, zsh, fish, powershell) is identical to click 8.5.1 for all inputs.
   - Example: FishComplete with help_max_length=None, item CompletionItem('deploy', help='Deploy the application to every configured environment') -> 'plain,deploy\tDeploy the application to every configured environment'
2. truncate_text(text, limit) returns text unchanged when len(text) <= limit. Otherwise it returns text[:limit - 3] + '...', whose length is exactly limit. Length is counted in Python str characters, and the '...' is three ASCII periods.
   - Example: truncate_text('Deploy the application to every configured environment', 30) -> 'Deploy the application to e...' (length 30); truncate_text('short', 30) -> 'short'; truncate_text('abcdef', 6) -> 'abcdef'
3. When help_max_length is an int, truncate_text is applied to CompletionItem.help in ZshComplete, FishComplete and PowerShellComplete format_completion. The truncated text is then passed through the same shell-specific escaping and layout as in click 8.5.1, so escaping is never skipped and never applied twice to the '...' marker.
   - Example: FishComplete, help_max_length=30, CompletionItem('deploy', help='Deploy the application to every configured environment') -> 'plain,deploy\tDeploy the application to e...'
4. Validation happens first in ZshComplete, FishComplete and PowerShellComplete format_completion, before any truncation and even when item.help is None or ''. If help_max_length is a bool, raise TypeError('help_max_length must be an int or None'). If it is an int less than 4, raise ValueError('help_max_length must be at least 4'). The type check runs before the value check.
   - Example: help_max_length=True -> TypeError('help_max_length must be an int or None'); help_max_length=3 with CompletionItem('x') -> ValueError('help_max_length must be at least 4'); help_max_length=4 with CompletionItem('x') -> 'plain,x'
5. BashComplete ignores help_max_length completely. It performs no validation and no truncation, so an invalid value such as 3 or True produces the same bash output as click 8.5.1.
   - Example: BashComplete with help_max_length=3 and CompletionItem('run', help='anything') -> the same output as with help_max_length=None
6. Items with help None or '' are never altered. The output is exactly the output the shell formatter produces in click 8.5.1 for those items, and validation from R4 still applies.
   - Example: FishComplete, help_max_length=10, CompletionItem('run') -> 'plain,run'; FishComplete, help_max_length=10, CompletionItem('run', help='') -> 'plain,run'
7. Help text is truncated by character count including any newline characters. Newlines are not removed, collapsed or treated specially by truncate_text. The truncation may cut a multi-line help string mid-line.
   - Example: truncate_text('ab\ncd\nef', 6) -> 'ab\nc...'; truncate_text('ab\ncd\nef', 9) -> 'ab\ncd\nef' (length 8, unchanged)
8. help_max_length is a class attribute resolved per formatter instance through normal attribute lookup. Setting it on a subclass (for example class MyFish(FishComplete): help_max_length = 20) affects only that subclass and its instances. The base ShellComplete value, other shell classes and other subclasses are unaffected, and no state is stored between calls.
   - Example: class Short(FishComplete): help_max_length = 12; after defining it, FishComplete.help_max_length is None and Short().help_max_length == 12
9. CompletionItem.type, CompletionItem.value and the candidate ordering returned by get_completions are never changed by help_max_length. Only the help portion of each formatted line changes.
   - Example: FishComplete, help_max_length=8, items [CompletionItem('a', type='dir', help='long description here'), CompletionItem('b', help='x')] -> lines 'dir,a\tlong de...' and 'plain,b\tx' in the same order as the items
10. truncate_text and help_max_length do not change the public signatures of ShellComplete.complete, ShellComplete.get_completions, shell_complete() or any existing class. Calling truncate_text with limit=None is not supported and raises TypeError from the comparison, as in plain Python.
   - Example: shell_complete(cli, {}, 'tool', '_TOOL_COMPLETE', 'source_fish') returns the same script as click 8.5.1 when no subclass sets help_max_length

## Part 4 - Out of scope

- Reading help_max_length from environment variables, config files or command-line options
- Truncating help text for bash completion or changing bash output in any way
- Word-aware or grapheme-aware truncation; truncation is by Python character count only
- Changing how CompletionItem stores or validates help text
- Adding per-item or per-parameter limits, or any new CompletionItem arguments
- Changing the escaping rules of any shell format
- Wrapping, padding or aligning completion menus or help columns

## Part 5 - Constraints

- Keep every existing click behaviour unchanged when the new feature is not used.
- Do not add third-party dependencies.
- All of click's existing tests must keep passing.
