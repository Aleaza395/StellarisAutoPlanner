"""Build and verify a public SAP archive. Never copy local logs, saves or handoff notes."""
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PUBLIC = ("README.md", "docs/星球方案步骤表.md", "docs/舰船设计对照表.md",
          "dist/build_report.json", "dist/validation_report.txt",
          "dist/install_mod.ps1", "dist/uninstall_mod.ps1")
PRIVATE = re.compile(r"(?i)(?:(?<![a-z])[a-z]:[\\/]|[\\/]users[\\/]|7656119\d{10}|launcher-v2\.sqlite.{0,10}[\\/])")


def run_checks():
    results = ["SAP offline verification | Stellaris 4.6.2 | game not launched"]
    for name in ("build_mod", "make_docs", "validate_mod", "check_script_docs", "test_offline"):
        proc = subprocess.run([sys.executable, str(ROOT/"tools"/(name+".py"))], cwd=ROOT,
                              env={**os.environ,"PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1"},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
        print(proc.stdout)
        if proc.returncode or "SKIPPED" in proc.stdout:
            raise SystemExit("Incomplete check: "+name)
        results += ["",name+".py",*(line for line in proc.stdout.splitlines()
                     if not line.startswith(("Loading vanilla Stellaris data","Mod written to")))]
    (DIST/"validation_report.txt").write_text("\n".join(results)+"\n",encoding="utf-8")


def main():
    run_checks()
    version = re.search(r'(?m)^version="([\d.]+)"',(ROOT/"mod/StellarisAutoPlanner.mod").read_text()).group(1)
    prefix = "StellarisAutoPlanner-"+version
    files = [ROOT/p for p in PUBLIC]
    files += sorted(p for p in (ROOT/"mod").rglob("*") if p.is_file() and p.suffix in (".mod",".txt",".yml"))
    package = {}
    for path in files:
        raw = path.read_bytes()
        content = raw.decode("utf-8-sig")
        if PRIVATE.search(content) or re.search("[□■]",content):
            raise ValueError("Review before publishing: "+path.name)
        package[prefix+"/"+path.relative_to(ROOT).as_posix()] = raw
    target = DIST/(prefix+".zip")
    temp = target.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as z:
        for name,raw in package.items():
            z.writestr(name,raw)
    with zipfile.ZipFile(temp) as z:
        if z.testzip() or set(z.namelist()) != set(package) or any(z.read(k)!=v for k,v in package.items()):
            raise ValueError("Archive contents do not match the verified build")
    temp.replace(target)
    print("Verified",target.name,len(package),"files")


if __name__ == "__main__":
    main()
