"""Refresh and verify the source API inventory in the agent handbook."""
import argparse
import ast
import hashlib
import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'docs' / 'AGENT_HANDBOOK.md'
MARKER = '<!-- GENERATED INDEX -->'

def describe(node, prefix=''):
    name = prefix + node.name
    if isinstance(node, ast.ClassDef):
        yield (name, node.lineno, node.end_lineno, ast.get_docstring(node))
        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield from describe(child,name+'.')
    else:
        signature = name+'('+ast.unparse(node.args)+')'
        if node.returns:
            signature += ' -> '+ast.unparse(node.returns)
        yield (signature,node.lineno,node.end_lineno,ast.get_docstring(node))

def index():
    lines = ['', '## فصل ۱۲ — فهرست خودکار توابع و کلاس‌ها', '',
             'هش SHA256 فایل‌ها برای تشخیص تغییر و شماره خطوط برای مراجعه سریع به سورس است.', '']
    paths = sorted((ROOT/'src').rglob('*.py')) + sorted((ROOT/'tests').glob('test_*.py')) + sorted((ROOT/'checks').glob('*.py')) + sorted((ROOT/'benchmarks').glob('*.py'))
    paths += sorted((ROOT/'scripts').glob('*.py'))
    paths += sorted((ROOT/'deploy/accounts').glob('*.py'))
    for path in paths:
        raw = path.read_bytes()
        tree = ast.parse(raw)
        lines.extend(['### `'+path.relative_to(ROOT).as_posix()+'`','',
                      'SHA256: `'+hashlib.sha256(raw).hexdigest()+'`',''])
        doc = ast.get_docstring(tree)
        if doc:
            lines.extend([doc.splitlines()[0],''])
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for name, start, end, description in describe(node):
                    text = f'- `{name}` — L{start}–{end}'
                    if description:
                        text += ' — '+description.splitlines()[0]
                    lines.append(text)
        lines.append('')
    return '\n'.join(lines).rstrip()+'\n'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    original = GUIDE.read_text()
    expected = original.split(MARKER)[0]+MARKER+'\n'+index()
    if args.check:
        if original != expected:
            print(''.join(difflib.unified_diff(original.splitlines(True), expected.splitlines(True),
                                              fromfile='current', tofile='expected')))
            raise SystemExit('Handbook index is stale; update narrative and regenerate.')
    else:
        GUIDE.write_text(expected)

if __name__ == '__main__':
    main()
