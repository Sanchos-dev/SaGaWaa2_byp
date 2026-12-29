#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

WIDGET_NS = "http://www.w3.org/ns/widgets"
TIZEN_NS = "http://tizen.org/ns/widgets"

DEVICE_UID = "5001"
DEVICE_HOME = "/opt/usr/home/owner"
DEVICE_TMP = f"{DEVICE_HOME}/share/tmp/sdk_tools"
DEVICE_DB = "/opt/dbspace/user/5001/.pkgmgr_parser.db"
DEFAULT_ADDR = "192.168.1.100:26101"


def run(cmd: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        check=check,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
    )


def sdb_cmd(sdb: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run([str(sdb), *args], check=check)


def push_with_retry(sdb: Path, src: Path | str, dst: str, attempts: int = 4) -> None:
    last = ""
    for i in range(attempts):
        res = run([str(sdb), "push", str(src), dst], check=False)
        if res.returncode == 0:
            return
        last = res.stdout or ""
        time.sleep(2)
    raise RuntimeError(f"sdb push not succesful for {src}: {last.strip()}")


def wait_for_device(sdb: Path, addr: str, timeout: int = 120) -> str:
    sdb_cmd(sdb, "connect", addr, check=False)
    deadline = time.time() + timeout
    announced = False
    while time.time() < deadline:
        out = sdb_cmd(sdb, "devices", check=False).stdout or ""
        device_line = ""
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0] == addr:
                device_line = line
                break
        if "\tdevice " in device_line or device_line.rstrip().endswith("\tdevice"):
            return device_line
        if "unauthorized" in device_line and not announced:
            print("authorize please.")
            announced = True
        elif not announced:
            print(f"waiting for watch on [addr} ...")
            announced = True
        time.sleep(2)
    raise RuntimeError(
        "cannot connect to watch"
        "well, fuck."
    )


def parse_config(app_dir: Path) -> dict:
    cfg_path = app_dir / "config.xml"
    if not cfg_path.exists():
        raise RuntimeError(f"no file {cfg_path}")
    root = ET.parse(cfg_path).getroot()

    def find(tag: str):
        return root.find(tag)

    tizen_app = root.find(f"{{{TIZEN_NS}}}application")
    if tizen_app is None:
        raise RuntimeError("in config.xml is no <tizen:application>")

    app_id = tizen_app.attrib.get("id") or root.attrib.get("id", "")
    package = tizen_app.attrib.get("package") or app_id.split(".")[0]
    api_version = tizen_app.attrib.get("required_version") or "4.0"
    version = root.attrib.get("version") or "1.0.0"

    name_el = find(f"{{{WIDGET_NS}}}name")
    desc_el = find(f"{{{WIDGET_NS}}}description")
    author_el = find(f"{{{WIDGET_NS}}}author")
    name = (name_el.text or "").strip() if name_el is not None else app_id
    description = (desc_el.text or "").strip() if desc_el is not None else name
    author = (author_el.text or "").strip() if author_el is not None else "sanchos"

    privileges = []
    for el in root.findall(f"{{{TIZEN_NS}}}privilege"):
        p = (el.attrib.get("name") or "").strip()
        if p and p not in privileges:
            privileges.append(p)

    if not app_id or not package:
        raise RuntimeError("in config.xml is no id/package of an app")

    return {
        "app_id": app_id,
        "package": package,
        "version": version,
        "api_version": api_version,
        "name": name,
        "description": description,
        "author": author,
        "privileges": privileges,
    }


def sql_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def build_sql(meta: dict, app_root: str, installed_time: int, package_size: int) -> str:
    q = sql_quote
    pkg = q(meta["package"])
    app_id = q(meta["app_id"])
    version = q(meta["version"])
    api = q(meta["api_version"])
    label = q(meta["name"])
    desc = q(meta["description"])
    author = q(meta["author"])
    root = q(app_root)
    exec_path = q(f"{app_root}/bin/{meta['app_id']}")
    icon_path = q(f"{DEVICE_HOME}/share/icons/{meta['app_id']}.png")

    lines = [
        "PRAGMA busy_timeout=8000;",
        "BEGIN IMMEDIATE;",
        f"DELETE FROM package_app_info WHERE package={pkg} OR app_id={app_id};",
        f"DELETE FROM package_app_localized_info WHERE app_id={app_id};",
        f"DELETE FROM package_info WHERE package={pkg};",
        f"DELETE FROM package_localized_info WHERE package={pkg};",
        f"DELETE FROM package_plugin_info WHERE pkgid={pkg};",
        f"DELETE FROM package_privilege_info WHERE package={pkg};",
        f"DELETE FROM package_update_info WHERE package={pkg};",
        f"""INSERT INTO package_info (
          package, package_type, package_version, package_api_version,
          package_tep_name, package_zip_mount_file, install_location, package_size,
          package_removable, package_preload, package_readonly, package_update,
          package_appsetting, package_nodisplay, package_system, author_name,
          author_email, author_href, installed_time, installed_storage,
          storeclient_id, mainapp_id, package_url, root_path, external_path,
          csc_path, package_support_mode, package_support_disable, package_disable,
          package_icon_type
        ) VALUES (
          {pkg}, 'wgt', {version}, {api},
          '', '', 'internal-only', {q(str(package_size))},
          'true', 'false', 'false', 'false',
          'false', 'false', 'false', {author},
          '', '', {q(str(installed_time))}, 'installed_internal',
          '', {app_id}, '', {root}, '',
          '', '0', 'false', 'false',
          ''
        );""",
        f"""INSERT INTO package_app_info (
          app_id, app_component, app_exec, app_nodisplay, app_type, app_onboot,
          app_multiple, app_autorestart, app_taskmanage, app_hwacceleration,
          app_screenreader, app_mainapp, app_recentimage, app_launchcondition,
          app_indicatordisplay, app_portraitimg, app_landscapeimg,
          app_guestmodevisibility, app_permissiontype, app_preload, app_submode,
          app_submode_mainid, app_installed_storage, app_process_pool,
          app_launch_mode, app_ui_gadget, app_support_mode, app_support_disable,
          app_disable, app_package_type, app_package_system, app_removable,
          app_package_installed_time, app_support_ambient, component_type,
          package, app_tep_name, app_zip_mount_file, app_background_category,
          app_root_path, app_api_version, app_effective_appid,
          app_splash_screen_display, app_external_path, app_setup_appid,
          app_icon_type
        ) VALUES (
          {app_id}, 'uiapp', {exec_path}, 'false', 'webapp', 'false',
          'false', 'false', 'true', 'default',
          'use-system-setting', 'true', 'false', 'false',
          'true', NULL, NULL,
          'true', 'normal', 'false', 'false',
          NULL, 'installed_internal', 'false',
          '', 'false', '0', 'false',
          'false', 'wgt', 'false', 'true',
          {q(str(installed_time))}, 'false', 'uiapp',
          {pkg}, NULL, NULL, 0,
          {root}, {api}, NULL,
          'true', NULL, NULL,
          NULL
        );""",
    ]

    for locale in ("No Locale", "ru-RU"):
        loc = q(locale)
        lines.append(
            f"""INSERT INTO package_localized_info (
              package, package_locale, package_label, package_icon,
              package_description, package_license, package_author
            ) VALUES ({pkg}, {loc}, {label}, {icon_path}, {desc}, '', {author});"""
        )
        lines.append(
            f"""INSERT INTO package_app_localized_info (
              app_id, app_locale, app_label, app_icon
            ) VALUES ({app_id}, {loc}, {label}, {icon_path});"""
        )

    lines.append(
        f"INSERT INTO package_plugin_info (pkgid, appid, plugin_type, plugin_name) "
        f"VALUES ({pkg}, NULL, 'tag', 'ui-application');"
    )
    for priv in meta["privileges"]:
        lines.append(
            f"INSERT INTO package_privilege_info (package, privilege, type) "
            f"VALUES ({pkg}, {q(priv)}, 'wgt');"
        )
    lines.append(
        f"INSERT INTO package_update_info (package, update_version, update_type) "
        f"VALUES ({pkg}, {version}, 'none');"
    )
    lines.append("COMMIT;")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="install SanchosByp/custom app")
    parser.add_argument("--addr", default=os.environ.get("ADDR", DEFAULT_ADDR), help=f"addr sdb, default: {DEFAULT_ADDR}")
    parser.add_argument("--no-launch", action="store_true", help="do not run app after install")
    parser.add_argument("--force", action="store_true", help="do not check model")
    parser.add_argument("--re-register", action="store_true", help="re-reg insecurity-manager (reboot needed after)")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    app_dir = root / "app"
    sdb_env = os.environ.get("SDB")
    if sdb_env:
        sdb = Path(sdb_env)
    elif (root / "tools" / "sdb").exists():
        sdb = root / "tools" / "sdb"
    else:
        found = shutil.which("sdb")
        sdb = Path(found) if found else Path("sdb")

    for path in (app_dir / "index.html", app_dir / "config.xml", app_dir / "icon.png", app_dir / "icon_152.png"):
        if not path.exists():
            print(f"Ошибка: не найден файл {path}", file=sys.stderr)
            return 1
    if not sdb.exists() or not os.access(sdb, os.X_OK):
        print(
                "ERR:cant found sdb.\n"
            "Install Tizen Studio / sdb add it in PATH, put in tools/sdb\n"
            "or set: SDB=/path/to/sdb ./install.sh --addr <ip>:26101",
            file=sys.stderr,
        )
        return 1

    meta = parse_config(app_dir)
    app_root = f"{DEVICE_HOME}/apps_rw/{meta['package']}"
    installed_time = int(time.time())
    package_size = sum(p.stat().st_size for p in app_dir.rglob("*") if p.is_file())

    print(f"conn {args.addr} ...")
    line = wait_for_device(sdb, args.addr)
    print(f"device: {line.strip()}")
    if ("SM-R830" not in line) and not args.force:
        print(
            "WARN: model is NOT SM-R830 "
            "be warned."
        )

    uid_line = sdb_cmd(sdb, "shell", "id -u").stdout.strip()
    if uid_line != DEVICE_UID:
        print(f"ERR: awaited uid {DEVICE_UID} (owner), we have: {uid_line!r}", file=sys.stderr)
        return 1

    print(f"app: {meta['name']} ({meta['app_id']}), packet {meta['package']}")

    marker = f"{DEVICE_TMP}/sbinst_pending_{meta['app_id']}"
    current_boot = (sdb_cmd(sdb, "shell", "cat /proc/sys/kernel/random/boot_id", check=False).stdout or "").strip()
    pending_boot = (sdb_cmd(sdb, "shell", f"cat {shlex.quote(marker)} 2>/dev/null || true", check=False).stdout or "").strip()
    if pending_boot and pending_boot == current_boot:
        print("installed but not rebooted.")
        return 0

    pkginfo = sdb_cmd(sdb, "shell", f"pkginfo --app {shlex.quote(meta['app_id'])} 2>&1 || true", check=False).stdout or ""
    installed_before = "Appid:" in pkginfo and meta["app_id"] in pkginfo

    sdb_cmd(sdb, "shell", f"app_launcher -k {shlex.quote(meta['app_id'])} >/dev/null 2>&1 || true", check=False)

    prefix = f"sbinst_{int(time.time())}"
    pushed = {
        "index": app_dir / "index.html",
        "config": app_dir / "config.xml",
        "icon": app_dir / "icon.png",
        "icon152": app_dir / "icon_152.png",
    }
    for key, local_path in pushed.items():
        remote = f"{DEVICE_TMP}/{prefix}_{key}"
        try:
            push_with_retry(sdb, local_path, remote)
        except RuntimeError as exc:
            print(f"Ошибка: {exc}", file=sys.stderr)
            return 1

    sql_text = build_sql(meta, app_root, installed_time, package_size)
    priv_args = " ".join(f"-s {shlex.quote(p)}" for p in meta["privileges"])
    fresh = not installed_before
    need_sm = fresh or args.re_register
    if need_sm:
        sm_cmd = (
            f'security-manager-cmd -n add -a "$APP_ID" -g "$PKG" -u {DEVICE_UID} -t 5.5 '
            f'-p "$A" rw {priv_args} --install-type local'
        )
    else:
        sm_cmd = 'echo "security-manager: already regged,skip"'
    if fresh or args.re_register:
        signal_cmd = f"cat /proc/sys/kernel/random/boot_id > {shlex.quote(marker)}"
    else:
        signal_cmd = f"rm -f {shlex.quote(marker)} || true"
    remote_script = f"""#!/bin/sh
OUTF="${{OUT:-/tmp/sbinst.out}}"
{{
set -e
T={shlex.quote(DEVICE_TMP)}
P={shlex.quote(prefix)}
APP_ID={shlex.quote(meta['app_id'])}
PKG={shlex.quote(meta['package'])}
A={shlex.quote(app_root)}
ICON152="$T/${{P}}_icon152"

mkdir -p "$A/bin" "$A/res/wgt" "$A/shared/res" "$A/cache" "$A/data" "$A/tmp"
cp "$T/${{P}}_index" "$A/res/wgt/index.html"
cp "$T/${{P}}_config" "$A/res/wgt/config.xml"
cp "$T/${{P}}_icon" "$A/res/wgt/icon.png"
cp "$ICON152" "$A/shared/res/$APP_ID.png"
mkdir -p {shlex.quote(DEVICE_HOME + '/share/icons')}
cp "$ICON152" {shlex.quote(DEVICE_HOME + '/share/icons')}/"$APP_ID.png"
cp "$ICON152" {shlex.quote(DEVICE_HOME + '/apps_rw/com.samsung.w-home/cache')}/"$APP_ID.png" 2>/dev/null || true
ln -sfn /usr/bin/wrt "$A/bin/$APP_ID"
chmod 755 "$A" "$A/bin" "$A/res" "$A/res/wgt" "$A/shared" "$A/shared/res" "$A/cache" "$A/data" "$A/tmp"
chmod 644 "$A/res/wgt/index.html" "$A/res/wgt/config.xml" "$A/res/wgt/icon.png" "$A/shared/res/$APP_ID.png"

{sm_cmd}

DB={shlex.quote(DEVICE_DB)}
sqlite3 "$DB" <<'SQL'
{sql_text}
SQL

{signal_cmd}
sync
echo INSTALL_OK
}} > "$OUTF" 2>&1
"""
    remote_script_path = f"{DEVICE_TMP}/{prefix}_install.sh"
    local_script = Path(f"/tmp/{prefix}_install.sh")
    local_script.write_text(remote_script, encoding="utf-8")
    try:
        try:
            push_with_retry(sdb, local_script, remote_script_path)
        except RuntimeError as exc:
            print(f"Ошибка: {exc}", file=sys.stderr)
            return 1

        unit = f"sbinst{int(time.time() * 1000)}"
        out_remote = f"{DEVICE_TMP}/{prefix}_out.txt"
        sdb_cmd(
            sdb,
            "shell",
            f"XDG_RUNTIME_DIR=/run/user/{DEVICE_UID} systemd-run --user --unit={unit} "
            f"--setenv=OUT={out_remote} /bin/sh {remote_script_path} >/dev/null 2>&1",
            check=False,
        )

        out = ""
        for _ in range(60):
            time.sleep(0.5)
            check = sdb_cmd(sdb, "shell", f"test -f {out_remote} && echo yes", check=False)
            if "yes" in (check.stdout or ""):
                out = sdb_cmd(sdb, "shell", f"cat {out_remote} 2>&1", check=False).stdout or ""
                if "INSTALL_OK" in out:
                    break
                
                time.sleep(1)
                out = sdb_cmd(sdb, "shell", f"cat {out_remote} 2>&1", check=False).stdout or ""
                if "INSTALL_OK" in out:
                    break
                break
        print(out.strip())
        if "INSTALL_OK" not in out:
            print("ERR: remote script failed.", file=sys.stderr)
            return 1
    finally:
        local_script.unlink(missing_ok=True)

    print("finish.")

    if fresh or args.re_register:
        print()
        print("re-reg. - restart.")
        return 0

    if args.no_launch:
        return 0

    time.sleep(1)
    print("starting an app ...")
    launch = sdb_cmd(sdb, "shell", f"app_launcher -s {shlex.quote(meta['app_id'])}; echo rc=$?", check=False)
    print((launch.stdout or "").strip())
    if "rc=0" not in (launch.stdout or ""):
        time.sleep(3)
        launch = sdb_cmd(sdb, "shell", f"app_launcher -s {shlex.quote(meta['app_id'])}; echo rc=$?", check=False)
        print((launch.stdout or "").strip())
    time.sleep(2)
    status = sdb_cmd(sdb, "shell", f"app_launcher -S 2>&1 | grep -F {shlex.quote(meta['app_id'])} || true", check=False)
    print("status:", (status.stdout or "").strip() or "not runnig, check screen")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\ncancelled.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f"ERR: {exc}", file=sys.stderr)
        sys.exit(1)
