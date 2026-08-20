#!/usr/bin/env python3
"""Unified crawler for Coinkite catalog and tag value samples."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from coinkite_client import (  # noqa: E402
    CoinkiteClient,
    CoinkiteConnectionError,
    CoinkiteTimeoutError,
    json_safe,
)
from server.display_log import format_compact_display, format_panels  # noqa: E402

DEFAULT_HOST = "na.blockclockmini.com"
DEFAULT_PORT = 21021


@dataclass
class CrawlReport:
    connection_ok: bool = True
    connection_lost: bool = False
    lost_at_phase: str | None = None
    lost_at_item: str | None = None
    lost_at_index: int | None = None
    lost_at_total: int | None = None
    error: str | None = None
    expected_groups: int = 0
    completed_groups: int = 0
    expected_tags: int = 0
    completed_values: int = 0
    value_errors: int = 0
    value_failed: int = 0
    failed_groups: list[str] = field(default_factory=list)
    failed_tags: list[str] = field(default_factory=list)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def pct(index: int, total: int) -> int:
    if total <= 0:
        return 100
    return int(round((index / total) * 100))


def truncate(value: str, max_len: int = 40) -> str:
    if len(value) <= max_len:
        return value
    return value[: max_len - 3] + "..."


def infer_kind(tag: str, tag_value: dict | None, group: str) -> str:
    if tag_value is None:
        return "failed"
    if tag_value.get("is_error"):
        return "error"
    if group == "static" or tag.startswith("static."):
        return "static"
    return "live"


def display_value(tag_value: dict | None, failed: bool) -> str:
    if failed or tag_value is None:
        return "FAILED"
    if tag_value.get("is_error"):
        return "ERROR"
    return format_compact_display(tag_value.get("contents"))


def build_primary_groups(group_tags: dict[str, list[str]]) -> dict[str, str]:
    primary: dict[str, str] = {}
    for group_name in sorted(group_tags):
        for tag in group_tags[group_name]:
            if tag not in primary:
                primary[tag] = group_name
    return primary


def load_catalog_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def retry_call(fn, retries: int, delay_ms: int):
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except CoinkiteConnectionError:
            raise
        except CoinkiteTimeoutError as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(delay_ms / 1000.0)
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("retry_call failed without exception")


def crawl_catalog(
    client: CoinkiteClient,
    args: argparse.Namespace,
    report: CrawlReport,
) -> tuple[list, list, dict[str, list[str]]]:
    print("Phase 1/2: Catalog")
    client.send_fire_and_forget("get_groups")
    pushed = client.wait_for_push(
        keys={"all_groups", "common_tags"},
        timeout=30.0,
        phase="catalog",
    )
    all_groups = pushed.get("all_groups")
    common_tags = pushed.get("common_tags", [])
    if not all_groups:
        raise RuntimeError("failed to receive all_groups from Coinkite")

    report.expected_groups = len(all_groups)
    group_tags: dict[str, list[str]] = {}

    for index, group_row in enumerate(all_groups, start=1):
        short_name = group_row[0]
        label = group_row[1] if len(group_row) > 1 else short_name
        report.lost_at_phase = "catalog"
        report.lost_at_item = short_name
        report.lost_at_index = index
        report.lost_at_total = len(all_groups)

        print(f"Groups [{index}/{len(all_groups)}] {pct(index, len(all_groups))}% — {short_name} ({label})")

        def fetch_group() -> dict:
            reply = client.send_await(
                "get_group",
                short_name,
                timeout=args.group_timeout,
                phase="catalog",
                item=short_name,
            )
            if "group_info" not in reply:
                raise CoinkiteTimeoutError(f"missing group_info for {short_name}")
            return reply

        try:
            reply = retry_call(fetch_group, args.group_retries, args.delay_ms)
            tags = list(reply["group_info"])
            group_tags[short_name] = tags
            report.completed_groups += 1
            if not args.quiet:
                print(f"Captured group: {short_name} \\ {len(tags)} tags")
        except (CoinkiteTimeoutError, RuntimeError) as exc:
            report.failed_groups.append(short_name)
            print(f"FAILED group: {short_name} \\ {exc}")
        time.sleep(args.delay_ms / 1000.0)

    unique_tags = sorted({tag for tags in group_tags.values() for tag in tags})
    report.expected_tags = len(unique_tags)
    print(f"Catalog complete: {report.completed_groups}/{report.expected_groups} groups, {len(unique_tags)} unique tags")
    return all_groups, common_tags if isinstance(common_tags, list) else [], group_tags


def crawl_values(
    client: CoinkiteClient,
    all_tags: list[str],
    primary_groups: dict[str, str],
    args: argparse.Namespace,
    report: CrawlReport,
) -> dict[str, dict]:
    print("\nPhase 2/2: Tag values")
    samples: dict[str, dict] = {}
    total = len(all_tags)
    report.expected_tags = total

    for index, tag in enumerate(all_tags, start=1):
        group = primary_groups.get(tag, "unknown")
        report.lost_at_phase = "values"
        report.lost_at_item = tag
        report.lost_at_index = index
        report.lost_at_total = total

        tag_value: dict | None = None
        failed = False

        def fetch_value() -> dict:
            reply = client.send_await(
                "get_value",
                tag,
                timeout=args.value_timeout,
                phase="values",
                item=tag,
            )
            if "tag_value" not in reply:
                raise CoinkiteTimeoutError(f"missing tag_value for {tag}")
            return reply["tag_value"]

        try:
            tag_value = retry_call(fetch_value, args.value_retries, args.delay_ms)
            report.completed_values += 1
            if tag_value.get("is_error"):
                report.value_errors += 1
        except CoinkiteTimeoutError:
            failed = True
            report.value_failed += 1
            report.failed_tags.append(tag)
        except CoinkiteConnectionError:
            raise

        value_text = truncate(display_value(tag_value, failed))
        progress = f"Values [{index}/{total}] {pct(index, total)}%"
        if not args.quiet:
            print(f"{progress}  {group} \\ {tag} \\ {value_text}")
        elif index == 1 or index == total or index % 25 == 0:
            print(f"{progress}  {group} \\ {tag} \\ {value_text}")

        if tag_value is not None:
            samples[tag] = {
                "inferred_kind": infer_kind(tag, tag_value, group),
                "group": group,
                "display": format_compact_display(tag_value.get("contents")),
                "panels_fmt": format_panels(tag_value.get("contents")),
                "tag_value": json_safe(tag_value),
                "crawled_at": utc_now(),
            }

        time.sleep(args.delay_ms / 1000.0)

    ok = report.completed_values - report.value_errors
    print(
        f"Values complete: {ok}/{total} ok, "
        f"{report.value_errors} is_error, {report.value_failed} failed"
    )
    return samples


def summarize_tag_samples(samples: dict[str, dict]) -> dict[str, int]:
    summary = {"total": len(samples), "ok": 0, "error": 0, "static": 0, "live": 0, "failed": 0}
    for entry in samples.values():
        kind = entry.get("inferred_kind", "live")
        if kind == "failed":
            summary["failed"] += 1
        elif kind == "error":
            summary["error"] += 1
        elif kind == "static":
            summary["static"] += 1
            if not entry["tag_value"].get("is_error"):
                summary["ok"] += 1
        else:
            summary["live"] += 1
            if not entry["tag_value"].get("is_error"):
                summary["ok"] += 1
    return summary


def write_outputs(
    args: argparse.Namespace,
    report: CrawlReport,
    all_groups: list | None,
    common_tags: list | None,
    group_tags: dict[str, list[str]] | None,
    samples: dict[str, dict] | None,
    host: str,
    port: int,
) -> None:
    crawled_at = utc_now()
    source_host = f"{host}:{port}"

    if all_groups is not None and group_tags is not None:
        catalog_payload = {
            "crawled_at": crawled_at,
            "source_host": source_host,
            "all_groups": all_groups,
            "common_tags": common_tags or [],
            "group_tags": group_tags,
        }
        args.catalog_output.parent.mkdir(parents=True, exist_ok=True)
        args.catalog_output.write_text(json.dumps(catalog_payload, indent=2), encoding="utf-8")

    if samples is not None:
        samples_payload = {
            "crawled_at": crawled_at,
            "source_host": source_host,
            "summary": summarize_tag_samples(samples),
            "tags": samples,
            "failed_tags": report.failed_tags,
            "failed_groups": report.failed_groups,
        }
        args.samples_output.parent.mkdir(parents=True, exist_ok=True)
        args.samples_output.write_text(json.dumps(samples_payload, indent=2), encoding="utf-8")

    report_payload = asdict(report)
    report_payload["crawled_at"] = crawled_at
    report_payload["source_host"] = source_host
    args.report_output.parent.mkdir(parents=True, exist_ok=True)
    args.report_output.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")


def print_final_summary(
    report: CrawlReport,
    args: argparse.Namespace,
    *,
    connection_line: str,
) -> int:
    if report.connection_lost:
        conn = f"PREMATURELY CLOSED — {report.error}"
        exit_code = 2
    elif report.failed_groups or report.failed_tags:
        conn = "OK (partial — some items failed)"
        exit_code = 1
    elif report.completed_groups < report.expected_groups:
        conn = "OK (incomplete catalog)"
        exit_code = 1
    else:
        conn = connection_line
        exit_code = 0

    print()
    print(f"Connection: {conn}")
    if report.expected_groups:
        unique = report.expected_tags
        print(f"Catalog:  {report.completed_groups}/{report.expected_groups} groups, {unique} tags")
    if report.completed_values or report.value_failed:
        ok = report.completed_values - report.value_errors
        print(
            f"Values:   {ok}/{report.expected_tags} ok "
            f"({report.value_errors} is_error, {report.value_failed} failed)"
        )
    if not args.values_only and report.expected_groups:
        print(f"Wrote {args.catalog_output}")
    if not args.catalog_only:
        print(f"Wrote {args.samples_output}")
    print(f"Wrote {args.report_output}")
    return exit_code


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--values-only", action="store_true")
    parser.add_argument("--catalog", type=Path, default=Path("data/catalog_snapshot.json"))
    parser.add_argument("--catalog-output", type=Path, default=Path("data/catalog_snapshot.json"))
    parser.add_argument("--samples-output", type=Path, default=Path("data/tag_samples.json"))
    parser.add_argument("--report-output", type=Path, default=Path("data/crawl_report.json"))
    parser.add_argument("--delay-ms", type=int, default=75)
    parser.add_argument("--group-retries", type=int, default=3)
    parser.add_argument("--value-retries", type=int, default=2)
    parser.add_argument("--group-timeout", type=float, default=15.0)
    parser.add_argument("--value-timeout", type=float, default=8.0)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = CrawlReport()
    all_groups: list | None = None
    common_tags: list | None = None
    group_tags: dict[str, list[str]] | None = None
    samples: dict[str, dict] | None = None
    connection_line = "OK"
    exit_code = 0

    client = CoinkiteClient(host=args.host, port=args.port)
    try:
        client.connect()
        if not args.values_only:
            all_groups, common_tags, group_tags = crawl_catalog(client, args, report)
            if not args.allow_partial and report.failed_groups:
                exit_code = 1
        else:
            catalog = load_catalog_file(args.catalog)
            all_groups = catalog.get("all_groups", [])
            common_tags = catalog.get("common_tags", [])
            group_tags = catalog.get("group_tags", {})
            report.expected_groups = len(all_groups)
            report.completed_groups = len(group_tags)
            report.expected_tags = len({t for tags in group_tags.values() for t in tags})

        if not args.catalog_only:
            if group_tags is None:
                raise SystemExit("--values-only requires a catalog with group_tags")
            all_tags = sorted({tag for tags in group_tags.values() for tag in tags})
            primary_groups = build_primary_groups(group_tags)
            samples = crawl_values(client, all_tags, primary_groups, args, report)
            if not args.allow_partial and report.failed_tags:
                exit_code = max(exit_code, 1)

        write_outputs(
            args,
            report,
            all_groups,
            common_tags,
            group_tags,
            samples,
            args.host,
            args.port,
        )
    except CoinkiteConnectionError as exc:
        report.connection_ok = False
        report.connection_lost = True
        report.error = str(exc)
        report.lost_at_phase = report.lost_at_phase or exc.phase
        report.lost_at_item = report.lost_at_item or exc.item
        connection_line = f"PREMATURELY CLOSED — {exc}"
        write_outputs(
            args,
            report,
            all_groups,
            common_tags,
            group_tags,
            samples,
            args.host,
            args.port,
        )
        print_final_summary(report, args, connection_line=connection_line)
        return 2
    finally:
        client.close()

    final_code = print_final_summary(report, args, connection_line=connection_line)
    return max(exit_code, final_code)


if __name__ == "__main__":
    raise SystemExit(main())
