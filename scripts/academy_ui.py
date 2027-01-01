"""Authenticated classroom checks with disposable data. Synthetic targets never open real SSH connections."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from academy_check import ROOT, cli, go, instance, login, row, start, wait_read


def traverse(page, url, tmp):
    f = tmp / "lac-test-notes"
    f.write_text("lesson")
    answers = ["hold", "hold", "no", "yes", "hold", "yes", "hold", "hold", "no"]
    second = ["yes", "no", "hold", "hold", "no", "hold", "no", "no", "hold"]
    for lap in range(2):
        for i in range(9):
            go(page, url, f"academy/{i+1}")
            page.locator(f'.academy nav [aria-current][href="#/academy/{i+1}"]').wait_for()
            assert not page.locator(".academy").evaluate("e=>[...e.childNodes].some(n=>n.nodeValue==='null')")
            if page.locator("input[name=path]").count():
                page.locator("input[name=path]").fill(str(f))
            if page.locator("input[name=unit]").count():
                page.locator("input[name=unit]").fill("cron.service")
            start(page)
            wait_read(page)
            page.locator(".ac-intro button").nth(2).click()
            if i in (0, 3, 8):
                for key in ("ActiveState", "SubState", "MainPID", "InvocationID"):
                    assert row(page, key).text_content() == cli("systemctl", "show", "cron.service", "-p", key, "--value"), key
            elif i == 1:
                assert cli("df", "-hT", "--", str(f)).splitlines()[0].split()[0] in row(page, "df").text_content()
                assert cli("findmnt", "-T", str(f), "-no", "MAJ:MIN") in row(page, "SOURCE MAJ:MIN TARGET FSTYPE").text_content()
            elif i == 2:
                assert cli("stat", "-c", "%A %a %u %g %i %n", str(f)) in row(page, "mode UID GID inode").text_content()
                assert cli("id") == row(page, "UID GID groups").text_content()
            elif i == 4:
                assert cli("ip", "addr", "show", "dev", "lo") == row(page, "inet · inet6").text_content().strip()
            elif i == 5:
                assert cli("ip", "-4", "route", "get", "127.0.0.1").splitlines()[0] in row(page, "dev · via · src").text_content()
            elif i == 6:
                assert cli("getent", "ahostsv4", "localhost") == row(page, "IPv4 · NSS").text_content()
                assert "SERVER:" in row(page, "A · DNS").text_content()
            elif i == 7:
                assert cli("cat", "/proc/sys/kernel/random/boot_id").replace("-", "") in row(page, "boots").text_content()
            page.locator(".academy > details:not(.ac-practice) summary").click()
            quiz = page.locator(".ac-practice")
            quiz.locator("summary").press("Enter")
            check = quiz.locator("button.primary")
            picks = quiz.locator("select")
            if not lap:
                check.click()
                expect(quiz).to_contain_text("기록하지")
                assert page.evaluate("k=>!localStorage.getItem(k)", "lac.classroom." + str(i))
                if i == 0:
                    picks.first.select_option("yes")
                    picks.last.select_option("2")
                    check.click()
                    expect(quiz).to_contain_text("다시 검토")
                    quiz.get_by_text("다른 조건").click()
                elif i == 1:
                    quiz.locator("button").nth(1).click()
                    expect(quiz.locator("summary")).to_contain_text("확인 전")
                    quiz.get_by_text("다른 조건").click()
                picks.first.select_option(second[i] if i < 2 else answers[i])
            else:
                expect(quiz.locator("summary")).to_contain_text("완료")
                picks.first.select_option((["no", "yes"] + second[2:])[i])
            picks.last.select_option(str(lap))
            check.click()
            expect(quiz).to_contain_text("근거에 맞습니다")
            expect(quiz.locator("summary")).to_contain_text("완료")
            page.locator(".academy textarea").first.fill("lac-test-volatile")
            assert not page.evaluate("JSON.stringify(localStorage).includes('lac-test-volatile')")
            if i == 8:
                page.locator(".academy textarea").last.fill("lac-test-report")
            print("lap", lap + 1, "lesson", i + 1, flush=True)
        page.reload()
        expect(page.locator(".academy textarea").first).to_have_value("")


def designs(page, url):
    for index, design in enumerate(["ember", "classic", "arena", "dense", "orbit"]):
        for lang, theme, w, h in [("ko", "light", 1366, 768), ("en", "dark", 1920, 1080)]:
            print(design, lang, theme, flush=True)
            page.set_viewport_size({"width": w, "height": h})
            page.evaluate("""([d,l,t])=>{localStorage.setItem('lac.design',d); localStorage.setItem('lac.lang',l);
                          localStorage.setItem('lac.theme',t)}""", [design, lang, theme])
            page.reload()
            page.locator(".academy .ac-intro button").first.press("Enter")
            page.locator(".ac-large").wait_for()
            assert page.evaluate("document.documentElement.dataset.theme") == theme
            page.locator("input[name=unit]").fill("cron.service")
            start(page)
            wait_read(page)
            for zoom in (1, 1.5):
                overflow = page.evaluate("""z => { document.body.style.zoom = z;
                  const a = document.querySelector('.academy');
                  return [a.scrollWidth - a.clientWidth, document.documentElement.scrollWidth - innerWidth]; }""", zoom)
                assert max(overflow) <= 2, (design, lang, zoom, overflow)
    print("10 design/brightness/language combinations, 2 zoom levels", flush=True)


def playback(page, url):
    page.set_viewport_size({"width": 1366, "height": 768})
    page.evaluate("""()=>{localStorage.setItem('lac.lang','ko');localStorage.setItem('lac.design','ember')}""")
    page.reload()
    go(page, url, "academy/1")
    page.locator(".academy").wait_for()
    page.route("**/api/servers", lambda r: r.fulfill(json={"items": [
        dict(id=j, name=f"lac-test-{j}", host="localhost", user="test", port=22, role="DB", status="ok")
        for j in [1, 2]]}))
    def switch(n):
        page.evaluate("async n => (await import('/ui/js/app.js')).selectTarget(n)", n)
        expect(page.locator(".ac-intro")).to_contain_text("lac-test-" + str(n))
    saved = []
    def respond(route):
        node = route.request.headers["x-lac-target"]
        if node == "1" and not saved:
            saved.append(route)
            return
        if node == "2" and len(saved) == 1:
            saved.append(route)
        elif node == "2" and len(saved) == 2:
            saved.append(route)
            route.abort()
            return
        route.fulfill(json=fixture(node))
    def fixture(n):
        keys = ["Id", "ActiveState", "SubState", "is-active", "is-enabled", "MainPID", "ExecMainStartTimestamp",
                "InvocationID", "PID PPID STAT COMM", "TCP LISTEN", "inode · size · mtime", "journal UTC"]
        rows = {k: dict(value="41" if k == "MainPID" else "node" + n, command="sample", group="runtime", at=1, exit=0) for k in keys}
        return dict(target=n, boot="same-boot", node="node" + n, epoch=100, started=100, ended=101, rows=rows)
    page.route("**/api/academy/observe", respond)
    switch(1)
    with page.expect_request("**/api/academy/observe"):
        page.locator(".ac-intro button.primary").click()
    switch(2)
    start(page)
    saved[0].fulfill(json=fixture("1"))
    page.wait_for_timeout(100)
    assert "node1" not in page.locator(".ac-board").inner_text()
    page.locator(".ac-intro button.primary").click()
    expect(page.locator(".ac-intro")).to_contain_text("미확인")
    assert row(page, "MainPID", False).text_content() == "41"
    wait_read(page)
    assert row(page, "MainPID").text_content() == "41"
    def wrong_node(route):
        route.fulfill(json={**fixture("2"), "node": "different-host"})
    page.route("**/api/academy/observe", wrong_node, times=1)
    page.locator(".ac-intro button.primary").click()
    expect(page.locator(".ac-intro")).to_contain_text("대상·부팅·시각")
    assert "different-host" not in page.locator(".ac-board").inner_text()
    switch(1)
    start(page)
    switch(2)
    expect(row(page, "MainPID", False)).to_have_text("41")
    print("synthetic delayed A, B, disconnect, return", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    with instance(args.root) as (url, pw, _, d), sync_playwright() as pwright:
        browser = pwright.chromium.launch()
        page = login(browser, url, pw)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        traverse(page, url, d)
        page.context.close()
        page = login(browser, url, pw)
        page.on("pageerror", lambda e: errors.append(str(e)))
        go(page, url, "academy/9")
        page.locator(".academy").wait_for()
        designs(page, url)
        playback(page, url)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
