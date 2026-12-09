#!/usr/bin/env python3
"""WorkBuddy 公开市场归档抓取脚本。

下载并解包腾讯 WorkBuddy / CodeBuddy 公开市场的三类动态数据源:
  - skills/      技能包(skill-marketplace.zip,全量镜像)
  - connectors/  连接器配置模板(connectors-config.zip,全量镜像)
  - experts/     专家包(expert_center.json + bundles/*.tar.gz,精准保留)

仅使用 Python 标准库;所有解包均做 zip-slip / tar 路径校验。
单个数据源下载或校验失败时保留上次归档,不中断其他数据源。
"""

import concurrent.futures as cf
import json
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "meta"
STATE_FILE = META / "fetch-state.json"

UA = {"User-Agent": "workbuddy-market-archive/1.0 (archive sync; contact via GitHub issues)"}
TIMEOUT = 120
RETRIES = 3

SKILLS_ZIP = "https://download.codebuddy.cn/skill-marketplace/skill-marketplace.zip"
CONNECTORS_ZIP = (
    "https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/"
    "connectors-config-v2/connectors-config.zip"
)
EXPERT_JSON = (
    "https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/"
    "workbuddy/expert-marketplace/expert_center.json"
)
EXPERT_BUNDLE = (
    "https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/"
    "workbuddy/expert-marketplace/bundles/{name}.tar.gz"
)

# experts 精准保留:只归档核心文本(提示词/清单/说明),跳过重型资源与脚本副本
EXPERT_KEEP_MAX_BYTES = 300_000
EXPERT_KEEP_DIR_PARTS = ((".codebuddy-plugin",), ("agents",))
EXPERT_KEEP_NAMES = {"settings.json", "SKILL.md"}
EXPERT_KEEP_PREFIXES = ("README",)

MIN_SKILL_MD = 150  # 校验阈值,防坏包清空归档
MIN_CONNECTOR_JSON = 400

MAX_NAME_BYTES = 120  # 单个路径分量 UTF-8 字节上限(ext4 上限 255;市场包内中文文件名被错误编码存为 mojibake,实际字节翻倍,收紧兜底)


def name_too_long(rel: str) -> bool:
    """路径任一分量超长则跳过,否则 GitHub Actions(Linux)写文件会 Errno 36。"""
    return any(len(part.encode("utf-8")) > MAX_NAME_BYTES for part in rel.split("/"))


def write_file_safe(target: Path, data: bytes) -> bool:
    """写单个文件;文件名过长等 OSError 时跳过(Linux runner 限制),返回是否成功。"""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return True
    except OSError:
        return False


def log(msg: str) -> None:
    print(msg, flush=True)


def http_get(url: str) -> bytes:
    last_err = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return resp.read()
        except Exception as err:  # noqa: BLE001 - 网络错误统一重试
            last_err = err
            wait = 2 ** attempt
            log(f"  重试 {attempt}/{RETRIES}({wait}s):{url} -> {err}")
            time.sleep(wait)
    raise RuntimeError(f"下载失败 {url}: {last_err}")


def _safe_target(dest: Path, rel: str) -> Path | None:
    """计算归一化后的目标路径;越界(zip-slip)返回 None。"""
    target = (dest / rel).resolve()
    if not str(target).startswith(str(dest.resolve()) + "/"):
        return None
    return target


def extract_zip_subtree(zf: zipfile.ZipFile, prefix: str, dest: Path) -> int:
    """把 zip 内 prefix/ 子树安全解包到 dest,返回解包文件数。"""
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    plen = len(prefix)
    for info in zf.infolist():
        name = info.filename
        if name.startswith("/") or ".." in name.split("/"):
            continue
        if not name.startswith(prefix):
            continue
        rel = name[plen:]
        if not rel or info.is_dir() or name_too_long(rel):
            continue
        target = _safe_target(dest, rel)
        if target is None:
            log(f"  跳过越界路径:{name}")
            continue
        if write_file_safe(target, zf.read(info)):
            count += 1
    return count


def extract_tar_safe(tf: tarfile.TarFile, dest: Path) -> int:
    """把 tar 安全解包到 dest(防路径穿越),返回解包文件数。"""
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for member in tf.getmembers():
        if not member.isfile():
            continue
        name = member.name
        if name.startswith("/") or ".." in name.split("/"):
            continue
        rel = name[2:] if name.startswith("./") else name
        if name_too_long(rel):
            continue
        target = _safe_target(dest, rel)
        if target is None:
            log(f"  跳过越界路径:{name}")
            continue
        src = tf.extractfile(member)
        if src is None:
            continue
        if write_file_safe(target, src.read()):
            count += 1
    return count


def mirror_replace(tmp: Path, dst: Path) -> None:
    """用临时目录整体替换归档目录(先备份,失败可回滚)。"""
    backup = dst.with_name(dst.name + ".bak")
    if backup.exists():
        shutil.rmtree(backup)
    if dst.exists():
        dst.rename(backup)
    try:
        tmp.rename(dst)
    except Exception:
        if backup.exists():
            backup.rename(dst)  # 回滚
        raise
    if backup.exists():
        shutil.rmtree(backup)


def expert_keep(rel: str, size: int) -> bool:
    """专家包文件的保留规则。rel 为去掉顶层 ./ 的相对路径。"""
    if size > EXPERT_KEEP_MAX_BYTES or name_too_long(rel):
        return False
    parts = rel.split("/")
    for dparts in EXPERT_KEEP_DIR_PARTS:
        n = len(dparts)
        if len(parts) >= n and tuple(parts[:n]) == dparts:
            return True
    name = parts[-1]
    if name in EXPERT_KEEP_NAMES:
        return True
    if name.startswith(EXPERT_KEEP_PREFIXES):
        return True
    return False


def sync_skills() -> dict:
    log("== skills ==")
    raw = http_get(SKILLS_ZIP)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "skills"
        with zipfile.ZipFile(__import__("io").BytesIO(raw)) as zf:
            extract_zip_subtree(zf, "skills/", tmp)
            meta_raw = None
            try:
                meta_raw = zf.read(".codebuddy-skill/marketplace.json")
            except KeyError:
                log("  警告:zip 内无 marketplace.json")
        n_skill = sum(1 for _ in tmp.rglob("SKILL.md"))
        log(f"  解包 {n_skill} 个技能包")
        if n_skill < MIN_SKILL_MD:
            raise RuntimeError(f"技能校验失败:仅 {n_skill} 个 SKILL.md(<{MIN_SKILL_MD}),保留旧数据")
        mirror_replace(tmp, ROOT / "skills")
        if meta_raw:
            META.mkdir(exist_ok=True)
            (META / "skill-marketplace.json").write_bytes(meta_raw)
    return {"count_skill_md": n_skill, "bytes": len(raw)}


def sync_connectors() -> dict:
    log("== connectors ==")
    raw = http_get(CONNECTORS_ZIP)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "connectors"
        with zipfile.ZipFile(__import__("io").BytesIO(raw)) as zf:
            extract_zip_subtree(zf, "connectors/", tmp)
            meta_raw = None
            try:
                meta_raw = zf.read(".codebuddy-connector/connectors.json")
            except KeyError:
                log("  警告:zip 内无 connectors.json")
        n_conn = sum(1 for p in tmp.glob("*/mcp.json"))
        log(f"  解包 {n_conn} 个连接器")
        if n_conn < MIN_CONNECTOR_JSON:
            raise RuntimeError(f"连接器校验失败:仅 {n_conn} 个 mcp.json(<{MIN_CONNECTOR_JSON}),保留旧数据")
        mirror_replace(tmp, ROOT / "connectors")
        if meta_raw:
            META.mkdir(exist_ok=True)
            (META / "connectors.json").write_bytes(meta_raw)
    return {"count": n_conn, "bytes": len(raw)}


def sync_experts() -> dict:
    log("== experts ==")
    catalog = json.loads(http_get(EXPERT_JSON).decode("utf-8"))
    experts = catalog.get("experts", [])
    plugins = sorted({e.get("plugin") for e in experts if e.get("plugin")})
    log(f"  catalog 含 {len(experts)} 位专家 / {len(plugins)} 个 bundle")

    dest = ROOT / "experts"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "expert_center.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    # 逐 bundle 下载并按保留规则写入;失败的 bundle 保留旧目录
    def fetch_one(name: str):
        raw = http_get(EXPERT_BUNDLE.format(name=name))
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / "bundle"
            with tarfile.open(fileobj=__import__("io").BytesIO(raw), mode="r:gz") as tf:
                count = extract_tar_safe(tf, tmp)
            target = dest / name
            shutil.rmtree(target, ignore_errors=True)
            kept = 0
            for f in sorted(tmp.rglob("*")):
                if not f.is_file():
                    continue
                rel = str(f.relative_to(tmp))
                if expert_keep(rel, f.stat().st_size):
                    out = target / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, out)
                    kept += 1
            return kept

    failed = []
    kept_total = 0
    with cf.ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(fetch_one, n): n for n in plugins}
        for i, fut in enumerate(cf.as_completed(futures), 1):
            name = futures[fut]
            try:
                kept_total += fut.result()
            except Exception as err:  # noqa: BLE001
                failed.append({"name": name, "error": str(err)[:200]})
            if i % 50 == 0:
                log(f"  进度 {i}/{len(plugins)}")

    # 清理 catalog 中已下架的专家目录
    for existing in dest.iterdir():
        if existing.is_dir() and existing.name not in set(plugins):
            log(f"  下架移除:{existing.name}")
            shutil.rmtree(existing)

    log(f"  完成,保留文件 {kept_total},失败 {len(failed)}")
    return {"experts": len(experts), "bundles": len(plugins), "kept_files": kept_total, "failed": failed}


def main() -> int:
    state = {"started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    exit_code = 0
    for key, fn in (("skills", sync_skills), ("connectors", sync_connectors), ("experts", sync_experts)):
        try:
            state["sources"][key] = fn()
        except Exception as err:  # noqa: BLE001
            state["sources"][key] = {"error": str(err)[:300]}
            exit_code = 1
            log(f"!! {key} 同步失败:{err}")
    state["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    META.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"状态已写入 {STATE_FILE}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
