"""Read-only, redacted diagnostic for the pinned backup symlink rejection."""
import base64
import contextlib
import datetime
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path("/root/linux-mt5-reports")
STAGE = Path("/root/mt5-stage-31.py")
STAGE_HASH = "1b68443ccfdfecee689a2e02334d1424371c889367866cf6d0edc01dc8623717"
PUBLIC_EXTRA = {"linux-mt5-dashboard.socket", "linux-mt5-dashboard.service"}
PUBLIC_DIRS = {"default.target.wants", "multi-user.target.wants", "timers.target.wants",
               "sockets.target.wants", "graphical.target.wants", "basic.target.wants"}


def allowed_names(source):
    names = {p.name for folder in ("systemd", "deploy/accounts")
             for p in (source / folder).glob("linux-mt5-*") if p.is_file()}
    for name in tuple(names):
        if "@." in name:
            names.update(name.replace("@.", "@" + role + ".") for role in ("PROP", "PERSONAL"))
    return names | PUBLIC_EXTRA


def lexical_reason(link, base):
    suffix = ".timer" if link.name.endswith(".timer") else ".service" if link.name.endswith(".service") else None
    if not link.parent.name.endswith((".wants", ".requires")):
        return "PARENT_NOT_ENABLEMENT"
    if suffix is None:
        return "UNIT_SUFFIX_UNSUPPORTED"
    match = re.fullmatch(r"(linux-mt5-[a-z0-9-]+@)(PROP|PERSONAL)" + re.escape(suffix), link.name)
    expected = match.group(1) + suffix if match else link.name
    target = base / expected
    raw = link.readlink()
    if raw.is_absolute() and raw != target:
        return "ABSOLUTE_TARGET_MISMATCH"
    if not raw.is_absolute() and raw != Path("..") / expected:
        return "RELATIVE_TARGET_MISMATCH"
    if target.is_symlink():
        return "TARGET_IS_SYMLINK"
    if not target.is_file():
        return "TARGET_NOT_REGULAR"
    return "OTHER_POLICY_REJECTION"


def describe(item, base, names):
    raw = item.readlink()
    target_name = raw.name if raw.name in names else "REDACTED"
    # No actual target path is resolved or emitted.
    if raw.is_absolute():
        location = "SAME_UNIT_BASE" if raw.parent == base else "OTHER_ABSOLUTE"
    else:
        location = "PARENT_RELATIVE" if raw.parent == Path("..") else "OTHER_RELATIVE"
    return " ".join(("name=" + (item.name if item.name in names else "REDACTED"),
                     "parent=" + (item.parent.name if item.parent.name in PUBLIC_DIRS else "OTHER"),
                     "target_name=" + target_name, "target_form=" + location))


def scan(runner, detail):
    bases = (
        ("runtime_config", runner.config, False),
        ("admin_config", runner.admin, False),
        ("user_units", runner.home / ".config/systemd/user", True),
        ("system_units", runner.root / "etc/systemd/system", True),
        ("account_adapter", runner.root / "usr/local/libexec/linux-mt5-accounts", False),
        ("polkit_rules", runner.root / "etc/polkit-1/rules.d", False))
    names = allowed_names(runner.source)
    rejects = accepted = ignored = 0
    for label, base, units in bases:
        if base.is_symlink():
            rejects += 1
            print("REJECT group=" + label + " reason=BASE_SYMLINK")
            detail.write(str(base) + "\n")
            continue
        if not base.exists():
            continue
        for item in sorted(base.rglob("*")):
            if not item.is_symlink():
                continue
            if units and not item.name.startswith("linux-mt5-"):
                ignored += 1
                continue
            if units:
                try:
                    runner.systemd_enablement_target(item, base)
                except ValueError as exc:
                    if str(exc) != "BACKUP_SYMLINK_REJECTED":
                        raise
                    reason = lexical_reason(item, base)
                else:
                    accepted += 1
                    continue
            else:
                reason = "NON_UNIT_SYMLINK"
            rejects += 1
            # Private path map stays on the server. Clipboard is redacted.
            detail.write(f"{rejects}: {item!s} -> {item.readlink()!s}\n")
            info = describe(item, base, names) if units else "name=REDACTED"
            print(f"REJECT id={rejects} group={label} reason={reason} {info}")
    print(f"accepted_links={accepted} ignored_unrelated={ignored} rejected_links={rejects}")
    return rejects


def main():
    os.umask(0o077)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    if (os.geteuid() != 0 or ROOT.is_symlink() or not ROOT.is_dir()
            or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o777 != 0o700):
        raise SystemExit("REPORT_DIRECTORY_UNTRUSTED")
    if (not STAGE.is_file() or STAGE.is_symlink() or STAGE.stat().st_uid != 0
            or STAGE.stat().st_mode & 0o077
            or hashlib.sha256(STAGE.read_bytes()).hexdigest() != STAGE_HASH):
        raise SystemExit("STAGE_TOOL_UNTRUSTED")
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="link-diagnostic-", delete=False) as report:
        with contextlib.redirect_stdout(report):
            print("UTC=" + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "mode=READ_ONLY_LINK_DIAGNOSTIC")
            try:
                spec = importlib.util.spec_from_file_location("stage_tool", STAGE)
                stage = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(stage)
                check = stage.load_stop().load_checks()
                runner = check.coordinator()
                stage.state(runner, ["staged"], "quiesced")
                check.services(runner, "3.1")
                with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, prefix="link-private-map-", delete=False) as detail:
                    rejected = scan(runner, detail)
                stage.state(runner, ["staged"], "quiesced")
                print("journal_steps=1/9 changes=NONE")
                print("RESULT=" + ("REVIEW" if rejected else "NO_REJECTED_LINK_FOUND"))
                rc = 3
            except Exception as error:
                print("code=" + type(error).__name__)
                print("RESULT=BLOCKED")
                rc = 2
    raw = Path(report.name).read_bytes()
    sys.stdout.buffer.write(raw)
    if sys.stdout.isatty():
        sys.stdout.buffer.write(b"\033]52;c;" + base64.b64encode(raw) + b"\a")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
