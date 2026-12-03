# SPDX-License-Identifier: AGPL-3.0-only
"""Finite, original samples executed by the real probes/state/render modules.

Nothing here discovers a URL, opens a connection or submits a notification.
The browser receives the results of this build-time computation, not a monitor.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict
import hashlib
import json
import sys
import time
from unittest.mock import patch

from watch import probes, render
from watch.http import HttpClient, HttpResponse
from watch.models import FileEntry, Mirror
from watch.state import AlertState

SAMPLE_CHUNKS = (b"a" * 16, b"b" * 16, b"c" * 8)
SAMPLE = b"".join(SAMPLE_CHUNKS)
MIRROR = Mirror("样例线路 A", "https://line.example.test/")
ENTRY = FileEntry("sample.bin", 40, 16,
                  [hashlib.md5(chunk).hexdigest() for chunk in SAMPLE_CHUNKS])
START = 1793491200  # 2026-11-01 00:00:00 UTC, a fixed simulation clock.
POLICY = {"fire_after": 2, "window": 3, "recover_after": 2,
          "remind_every_hours": 6.0}


def deny_network(event, args):
    """Process audit hook: even accidental future network calls must fail."""
    if event in {"socket.connect", "socket.bind", "socket.getaddrinfo",
                 "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto"}:
        raise RuntimeError("Offline replay build refuses network access")


class FixedClient(HttpClient):
    """A closed response table. Unknown routes fail; there is no fallback."""

    def __init__(self, responses):
        self.responses = dict(responses)
        self.calls = []

    async def fetch(self, url, *, headers=None, max_bytes=None):
        if url not in self.responses:
            raise AssertionError("No fixed response for requested sample route")
        response = self.responses[url]
        request_headers = dict(headers or {})
        if url == MIRROR.url_for(ENTRY.name):
            if request_headers != {"Range": "bytes=0-15"}:
                raise AssertionError("Unexpected sample Range request")
        if max_bytes is not None and len(response.body) > max_bytes:
            raise AssertionError("Fixed response exceeds caller's byte budget")
        self.calls.append({"url": url, "headers": request_headers,
                           "maxBytes": max_bytes})
        return response

    async def digest(self, url, *, headers=None, max_bytes=None):
        raise AssertionError("Streaming fetch is outside this fixed replay")


def response(body, status=206):
    return HttpResponse(status=status, body=body, elapsed_ms=10,
                        headers={"Content-Range": "bytes 0-15/40",
                                 "Content-Length": str(len(body))})


def manifest(valid):
    payload = {ENTRY.name: {"size": ENTRY.size, "chunk_size": ENTRY.chunk_size,
                           "chunks": list(ENTRY.chunks)}} if valid else {}
    return HttpResponse(status=200, headers={"Content-Type": "application/json"},
                        body=json.dumps(payload).encode(), elapsed_ms=10)


def labels(zh, en):
    return {"zh": zh, "en": en}


SCENARIOS = (
    {"id": "integrity", "title": labels("字节错误，何时告警？", "When do bad bytes trigger an alert?"),
     "summary": labels("两轮失败确认；未知不算恢复；连续两轮正确才恢复。",
                       "Confirm two failures; unknown cannot heal; recover after two successful rounds."),
     "steps": [
         ("good", "healthy", "基线正确", "Healthy baseline"),
         ("bad", "window", "第一次内容错误", "First content mismatch"),
         ("bad", "fire", "达到失败窗口", "Failure window reached"),
         ("unknown", "unknown", "本轮清单无效", "This round has invalid metadata"),
         ("good", "recovering", "第一次正确", "First successful round"),
         ("good", "recover", "确认恢复", "Recovery confirmed")]},
    {"id": "range", "title": labels("HTTP 200，也会失败", "HTTP 200 can still fail"),
     "summary": labels("服务忽略 Range 返回整包；状态码成功不代表分块下载可用。",
                       "The server ignores Range and returns the whole file; a success status is insufficient."),
     "steps": [
         ("whole", "window", "整包替代分块", "Whole file instead of a chunk"),
         ("whole", "fire", "确认 Range 故障", "Range failure confirmed"),
         ("good", "recovering", "恢复 206 响应", "A 206 response returns"),
         ("good", "recover", "确认 Range 恢复", "Range recovery confirmed")]},
    {"id": "suppression", "title": labels("先报根因，避免刷屏", "Report the cause, suppress the noise"),
     "summary": labels("清单先于分块处理；清单告警中，下游内容错误仍记录但不重复通知。",
                       "Process the manifest first; downstream corruption stays recorded while its alert is suppressed."),
     "steps": [
         ("upstream", "window", "空清单与坏分块", "Empty manifest and corrupt chunk"),
         ("upstream", "suppressed", "只产生清单告警", "Only the manifest emits an alert"),
         ("downstream", "suppressed", "清单第一次正确", "First healthy manifest"),
         ("downstream", "unblocked", "清单恢复，分块仍坏", "Manifest recovers; the chunk is still bad"),
         ("both-good", "recovering", "分块第一次正确", "First healthy chunk"),
         ("both-good", "recover", "分块确认恢复", "Chunk recovery confirmed")]},
    {"id": "mute", "title": labels("静音暂停通知，不暂停检查", "Mute notifications, keep checking"),
     "summary": labels("维护窗口仍推进状态；解除静音后的下一轮才产生待发告警。",
                       "State advances during maintenance; the next unmuted round produces the pending alert."),
     "steps": [
         ("mute-bad", "muted", "开始两分钟静音", "Start a two-minute mute"),
         ("bad", "muted", "故障已确认，仍静音", "Failure confirmed, still muted"),
         ("unmute-bad", "fire", "解除静音后检查", "Check after unmuting"),
         ("good", "recovering", "第一次正确", "First successful round"),
         ("good", "recover", "确认恢复", "Recovery confirmed")]}
)

REASONS = {
    "healthy": labels("分块字节与清单 MD5 一致；未提供速率阈值，所以速率保持未判定。",
                      "The chunk matches the manifest MD5. Speed remains unknown because no threshold was supplied."),
    "window": labels("记录这次失败，但 3 轮窗口尚未累计 2 次失败，不生成通知。",
                     "Record the failure. Fewer than two failures in the three-round window means no notification."),
    "fire": labels("同一检查达到 2/3 失败窗口，生成首次告警文本；此处只显示，不发送。",
                   "The same check reaches the 2-of-3 window and produces an initial alert text. It is displayed, never sent."),
    "unknown": labels("清单缺少有效块摘要，探针返回 unknown；已有故障不被当作恢复，窗口也不被改写。",
                      "Missing valid chunk digests yields unknown. It neither heals the active failure nor changes its window."),
    "recovering": labels("本轮判据成功，但仍需第二轮连续成功才能确认恢复。",
                         "This round passes, but recovery requires a second consecutive successful round."),
    "recover": labels("连续两轮成功，真实状态机生成恢复通知；页面没有连接任何消息适配器。",
                      "Two consecutive successes produce a recovery notification. No messaging adapter is connected."),
    "suppressed": labels("清单处于告警状态，下游坏分块保留 FIRING，但其 suppress_key 阻止重复通知。",
                         "The manifest is firing. The corrupt chunk remains FIRING, but its suppress_key blocks a duplicate notification."),
    "unblocked": labels("清单两轮正确后恢复；同轮仍失败的分块解除抑制，产生它的首次告警。",
                        "The manifest recovers after two successful rounds. The still-failing chunk is unblocked and emits its first alert."),
    "muted": labels("静音只阻止通知输出；失败窗口与故障状态仍按真实判据推进。",
                    "Mute prevents notification output only; the failure window and state still advance.")
}


async def generate():
    scenarios = []
    for definition in SCENARIOS:
        state = AlertState(**POLICY)
        steps = []
        for index, (kind, reason, zh, en) in enumerate(definition["steps"]):
            now = START + index * 60
            if kind == "mute-bad":
                state.mute(120, now=now)
            if kind == "unmute-bad":
                state.unmute()
            bad = kind in {"bad", "upstream", "downstream", "mute-bad", "unmute-bad"}
            body = b"x" * 16 if bad else SAMPLE_CHUNKS[0]
            status = 200 if kind == "whole" else 206
            if kind == "whole":
                body = SAMPLE
            responses = {MIRROR.url_for(ENTRY.name): response(body, status)}
            with_manifest = definition["id"] == "suppression"
            if with_manifest:
                responses[MIRROR.url_for("manifest.json")] = manifest(kind != "upstream")
            client = FixedClient(responses)
            results = []
            if with_manifest:
                manifest_result, _ = await probes.probe_manifest(client, MIRROR)
                results.append(manifest_result)
            entry = FileEntry(ENTRY.name, ENTRY.size, ENTRY.chunk_size, []) if kind == "unknown" else ENTRY
            results.extend(await probes.probe_chunk(client, MIRROR, entry, 0))
            notes = state.ingest(results, now=now)
            groups = render.group_notifications(notes, 1,
                        active_results=state.active_results(), mirror_names=[MIRROR.name])
            # Real rendering, with the sample clock explicitly displayed in UTC.
            with patch.object(render.time, "localtime", time.gmtime):
                messages = [str(render.render_group(group, enabled_mirrors=1,
                            mirror_names=[MIRROR.name], prefix="离线样例", at_all=False))
                            for group in groups]
                status_text = render.render_status(results, muted_until=state.muted_until, now=now)
            steps.append({
                "id": index, "at": time.strftime("%H:%M:%S", time.gmtime(now)),
                "epoch": now, "title": labels(zh, en), "reason": REASONS[reason],
                "reasonCode": reason, "inputs": {
                    "manifest": asdict(entry),
                    "responseStatus": status if kind != "unknown" else None,
                    "responseBodyAscii": body.decode() if kind != "unknown" else None,
                    "responseBodyMd5": hashlib.md5(body).hexdigest() if kind != "unknown" else None,
                    "responseHeaders": responses[MIRROR.url_for(ENTRY.name)].headers if kind != "unknown" else {},
                    "manifestResponse": json.loads(responses[MIRROR.url_for("manifest.json")].body) if with_manifest else None,
                    "latencyMs": 10, "minimumSpeedKbps": None,
                    "requests": client.calls
                }, "results": [asdict(result) | {"key": result.key} for result in results],
                "notifications": [asdict(note) for note in notes],
                "messages": messages, "statusText": status_text,
                "state": state.to_dict(), "muted": state.is_muted(now),
                "counts": {
                    "pass": sum(result.ok and not result.unknown for result in results),
                    "fail": sum(result.counts_as_failure() for result in results),
                    "unknown": sum(result.unknown for result in results),
                    "firing": len(state.firing()), "messages": len(messages)
                }
            })
        scenarios.append({key: value for key, value in definition.items() if key != "steps"} | {"steps": steps})
    return {"schema": 1, "mode": "build-time-python-offline-replay", "clock": "fixed UTC",
            "policy": POLICY, "originalSample": {"bytes": len(SAMPLE), "sha256": hashlib.sha256(SAMPLE).hexdigest()},
            "network": False, "notificationDelivery": False, "scenarios": scenarios}


def generate_sync():
    return asyncio.run(generate())


if __name__ == "__main__":
    sys.addaudithook(deny_network)
    print(json.dumps(generate_sync(), ensure_ascii=False, sort_keys=True, indent=2))
