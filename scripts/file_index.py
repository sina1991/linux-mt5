"""Generate the tracked file map and check standard documentation."""
import argparse
import ast
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/FILE_INDEX.md'
DOCS = 'AGENT_HANDBOOK ARCHITECTURE MODULES FILE_INDEX PROJECT_STATE TASKS CHANGELOG DEPLOYMENT TESTING'.split()


def describe(name):
    path = ROOT/name
    if path == OUT:
        return 'فهرست خودکار فایل‌ها'
    if path.suffix == '.py':
        tree = ast.parse(path.read_bytes())
        doc = ast.get_docstring(tree)
        if doc:
            return doc.splitlines()[0]
        names = [x.name for x in tree.body if isinstance(x, (ast.ClassDef, ast.FunctionDef))]
        return ('آزمون ' if path.name.startswith('test_') else 'تعریف ') + ', '.join(names[:4] or [path.parent.name])
    if path.suffix == '.md':
        return next((s[2:] for s in path.read_text().splitlines() if s.startswith('# ')), 'مرجع '+path.stem)
    if path.suffix == '.service':
        return next(s[12:] for s in path.read_text().splitlines() if s.startswith('Description='))
    return {'trade':'CLI', 'mt5-admin':'مدیریت استقرار', 'mt5-account':'مدیریت ناظر دمو',
            'install.sh':'نصب و بازگشت', 'update.sh':'به‌روزرسانی کنترل‌شده',
            'pyproject.toml':'مشخصات بسته', '.gitignore':'موارد خارج از Git',
            'tests.yml':'آزمون خودکار GitHub'}.get(path.name,path.stem)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    files = set(subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split(chr(0))) - {''}
    required = {'docs/'+s+'.md' for s in DOCS} | {'AGENTS.md','README.md','update.sh'}
    if required-files:
        raise SystemExit('Missing tracked files: '+str(sorted(required-files)))
    rows = ['# فهرست فایل‌ها', '', 'پس از git add، فرمان python3 scripts/file_index.py را اجرا کنید.', '']
    for name in sorted(files):
        link = name[5:] if name.startswith('docs/') else '../'+name
        rows.append(f'- [{name}]({link}) — {describe(name)}')
    body = '\n'.join(rows)+'\n'
    if args.check:
        if OUT.read_text() != body:
            raise SystemExit('Run python3 scripts/file_index.py')
    else:
        OUT.write_text(body)


if __name__ == '__main__':
    main()
