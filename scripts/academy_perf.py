"""Local Playwright measurements for docs/education/PERFORMANCE.md. Requires psutil in the test venv."""
import argparse
import contextlib
import json
import math
from pathlib import Path
import time

import psutil
from playwright.sync_api import sync_playwright, expect

from academy_check import ROOT, instance, login, go, start, row, wait_read, cli, setup_service, nginx_lab


def percentiles(series):
    a = sorted(series)
    return [round(a[math.ceil(p * len(a)) - 1], 2) for p in (.5, .95, 1)]


def metrics(proc):
    c = proc.cpu_times()
    return dict(cpu=c.user + c.system + c.children_user + c.children_system,
                rss=sum(p.memory_info().rss for p in [proc, *proc.children(recursive=True)] if p.is_running()) / 2**20,
                fd=proc.num_fds(), conn=len(proc.net_connections()), disk=proc.io_counters().write_bytes)


def browsers():
    total = 0
    for child in psutil.Process().children(recursive=True):
        try:
            if "chrome" in child.name() or "headless" in child.name():
                total += child.memory_info().rss
        except psutil.NoSuchProcess:
            continue
    return round(total / 2**20, 1)


def browser_cost(cdp):
    return {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}


def measure(page):
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")
    cdp.send("Network.enable")
    transfer = []
    cdp.on("Network.loadingFinished", lambda e: transfer.append(e["encodedDataLength"]))
    return cdp, transfer


def paint(page):
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))")


def common(browser, root):
    with instance(root) as (url, pw, child, _):
        page = login(browser, url, pw, "dashboard")
        proc = psutil.Process(child.pid)
        cdp, sizes = measure(page)
        base = metrics(proc)
        t0 = time.monotonic()
        go(page, url, "dashboard")
        page.locator(".eb-hero h1:not(:empty)").wait_for()
        paint(page)
        first = (time.monotonic() - t0) * 1000
        results = []
        for dest in ["services", "processes", "services"]:
            t = time.monotonic()
            with page.expect_response(lambda r: "/api/" + dest in r.url):
                if not results:
                    page.locator('.eb a.go[href="#/services"]').first.click()
                else:
                    go(page, url, dest)
            page.locator("main table.t tbody tr").first.wait_for()
            paint(page)
            results.append((time.monotonic() - t) * 1000)
        active = metrics(proc)
        end = time.monotonic()
        tasks = browser_cost(cdp)["TaskDuration"]
        count, size = len(sizes), sum(sizes)
        go(page, url, "dashboard")
        page.locator(".eb-hero h1:not(:empty)").wait_for()
        page.wait_for_timeout(3000)
        rest = metrics(proc)
        idle_start = time.monotonic()
        page.wait_for_timeout(12000)
        idle = metrics(proc)
        elapsed = time.monotonic() - idle_start
        result = dict(first=first, action=results[0], switches=results[1:],
                      cpu=100 * (active["cpu"] - base["cpu"]) / (end - t0),
                      idle=100 * (idle["cpu"] - rest["cpu"]) / elapsed,
                      rss=idle["rss"], chrome=browsers(), tasks=tasks * 1000, requests=count,
                      transfer=size / 1024, disk=(active["disk"] - base["disk"]) / 1024)
        page.context.close()
        return result


def cross(browser, roots):
    results = {label: [] for label in roots}
    order = list(roots)
    for _ in range(3):
        for label in order:
            r = common(browser, roots[label])
            print(label, json.dumps(r), flush=True)
            results[label].append(r)
        order.append(order.pop(0))
    for label, rr in results.items():
        print(label, json.dumps({k: percentiles([x for r in rr for x in (r[k] if k == "switches" else [r[k]])])
                                 for k in rr[0]}), flush=True)


def soak(browser, duration, log, binary):
    with instance() as (url, pw, child, _), (nginx_lab(binary) if binary else contextlib.nullcontext()) as lab:
        proc = psutil.Process(child.pid)
        page = login(browser, url, pw)
        errors = []
        page.on("pageerror", lambda e: errors.append(type(e).__name__))
        cdp, sizes = measure(page)
        ticks = []
        page.on("response", lambda r: ticks.append((time.monotonic(), r.status)) if r.url.endswith("/observe") else None)
        go(page, url, "academy/1")
        if lab:
            setup_service(page, lab)
        else:
            page.locator('input[name="unit"]').fill("cron.service")
            start(page)
        cmd = ["systemctl", "--user", "show", lab[0]] if lab else ["systemctl", "show", "cron.service"]
        assert row(page, "MainPID", False).text_content() == cli(*cmd, "-p", "MainPID", "--value")
        wait_read(page)
        moves = []
        for _ in range(100):
            t = time.monotonic()
            go(page, url, "academy/6")
            page.locator('input[name="destination"]').wait_for()
            go(page, url, "academy/1")
            page.locator(".ac-head").wait_for()
            expect(page.locator(".ac-intro [role=status]")).to_contain_text("자동 확인")
            paint(page)
            moves.append((time.monotonic() - t) * 1000)
        print("100 round trips", percentiles(moves), flush=True)
        page.evaluate("""() => {
          Object.defineProperty(document, 'hidden', {configurable:true, value:true});
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        hidden = len(ticks)
        page.wait_for_timeout(6200)
        assert len(ticks) == hidden
        page.evaluate("""() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }""")
        page.wait_for_timeout(1000)
        assert len(ticks) == hidden + 1
        print("hidden (simulated) 0 requests, return 1", flush=True)
        ticks.clear()
        sizes.clear()
        t0 = time.monotonic()
        base = metrics(proc)
        values, delays = [], []
        with log.open("w") as out:
            while time.monotonic() - t0 < duration:
                if lab and len(delays) < 12 and time.monotonic() - t0 >= len(delays)*300:
                    changed = time.monotonic()
                    cli("systemctl", "--user", "restart", lab[0])
                    invocation = cli(*cmd, "-p", "InvocationID", "--value")
                    expect(row(page, "InvocationID")).to_have_text(invocation, timeout=8500)
                    delays.append(round(1000 * (time.monotonic() - changed)))
                page.wait_for_timeout(10000)
                t = time.monotonic()
                wait_read(page)
                paint(page)
                latency = (time.monotonic() - t) * 1000
                elapsed = time.monotonic() - t0
                m = metrics(proc)
                sample = dict(seconds=round(elapsed, 1), ms=round(latency), requests=len(ticks), chrome=browsers(),
                              heap=round(browser_cost(cdp)["JSHeapUsedSize"] / 2**20, 2), **m)
                values.append(sample)
                print(json.dumps(sample), file=out, flush=True)
                if len(values) % 30 == 0:
                    print(sample, flush=True)
        for edge in (values[:], values[::-1]):
            span = [r for r in edge if abs(r["seconds"] - edge[0]["seconds"]) < 600]
            print("window", {k: percentiles([r[k] for r in span]) for k in ("ms", "rss", "chrome", "heap", "conn", "fd")})
        if delays:
            print("restarts", delays, percentiles(delays))
        print("soak", dict(seconds=elapsed, cpu=100 * (m["cpu"] - base["cpu"]) / elapsed,
                           requests=len(ticks), per_minute=60 * len(ticks) / elapsed, transfer_kib=sum(sizes)/1024,
                           disk_kib=(m["disk"] - base["disk"])/1024, errors=len(errors),
                           bad=sum(status != 200 for _, status in ticks), max_gap=max(b[0]-a[0] for a,b in zip(ticks,ticks[1:]))))
        assert not errors and all(status == 200 for _, status in ticks)
        page.context.close()
    assert child.poll() is not None
    if lab:
        socket_check("http://127.0.0.1:" + str(lab[1])).close()
    with socket_check(url):
        print("LAC stopped, port closed", flush=True)


def socket_check(url):
    import socket
    s = socket.socket()
    assert s.connect_ex(("127.0.0.1", int(url.rsplit(":", 1)[1]))) != 0
    return s


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--nginx", type=Path)
    parser.add_argument("--soak", type=int)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--stable", type=Path)
    parser.add_argument("--education", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        print(browser.version, flush=True)
        if args.soak:
            soak(browser, args.soak, args.log, args.nginx)
        else:
            cross(browser, {"stable": args.stable, "education": args.education, "candidate": ROOT})
        browser.close()
