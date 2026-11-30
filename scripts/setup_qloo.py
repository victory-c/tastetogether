"""Update Qloo configuration while preserving unrelated dotenv records."""
import getpass
import json
import os
import re
import tempfile
from pathlib import Path

ASSIGNMENT = re.compile(r'[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*')


def replace_values(content, values):
    """Keep complete records; reject unsupported syntax before writing."""
    kept = []
    position = 0
    while position < len(content):
        start = position
        end = content.find('\n', start)
        end = len(content) if end < 0 else end + 1
        line = content[start:end]
        if not line.strip() or line.lstrip().startswith('#'):
            kept.append(line)
            position = end
            continue
        match = ASSIGNMENT.match(content, start)
        if not match:
            raise ValueError('Unsupported .env.local syntax; no changes saved.')
        value_start = match.end()
        if content[value_start:value_start + 1] in ("'", '"'):
            quote = content[value_start]
            cursor = value_start + 1
            while cursor < len(content):
                if content[cursor] == '\\' and content[cursor + 1:cursor + 2] in (quote, '\\'):
                    cursor += 2
                elif content[cursor] == quote:
                    break
                else:
                    cursor += 1
            if cursor >= len(content):
                raise ValueError('Unterminated quoted value in .env.local; no changes saved.')
            end = content.find('\n', cursor + 1)
            end = len(content) if end < 0 else end + 1
            trailing = content[cursor + 1:end].strip()
            if trailing and not trailing.startswith('#'):
                raise ValueError('Unsupported text after quoted value; no changes saved.')
        if match.group(1) not in values:
            kept.append(content[start:end])
        position = end
    result = ''.join(kept)
    if result and not result.endswith('\n'):
        result += '\n'
    return result + ''.join(f'{name}={json.dumps(value)}\n' for name, value in values.items())


def save_key(path, key):
    if path.is_symlink():
        raise ValueError('Remove the .env.local symlink before running setup.')
    if not key or any(ord(char) < 32 or ord(char) == 127 for char in key):
        raise ValueError('The key is empty or contains control characters; no changes saved.')
    content = path.read_bytes().decode('utf-8') if path.exists() else ''
    updated = replace_values(content, {
        'QLOO_API_KEY': key,
        'QLOO_API_URL': 'https://hackathon.api.qloo.com',
    })
    fd, temporary = tempfile.mkstemp(prefix='.env.local.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as output:
            output.write(updated)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main():
    path = Path(os.environ['QLOO_ENV_FILE'])
    try:
        key = getpass.getpass('Enter your Qloo API key (input is hidden): ').strip()
        save_key(path, key)
    except (EOFError, KeyboardInterrupt):
        raise SystemExit('\nCancelled; no changes saved.')
    except ValueError as error:
        raise SystemExit(str(error))
    print('Saved to .env.local (readable and writable only by the current user).')
    print('Restart your development server to load the updated configuration.')


if __name__ == '__main__':
    main()
