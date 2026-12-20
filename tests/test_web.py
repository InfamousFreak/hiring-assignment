import threading
import urllib.error
import urllib.request

from crashcat.store import Store
from crashcat.web import make_server

from .test_store import MOOD, StoreCase, block


class WebTest(StoreCase):
    def setUp(self):
        super().setUp()
        ready = threading.Event()

        def run():
            # SQLite connections belong to the thread that made them.
            store = Store(str(self.folder / "web.db"))
            self.server = make_server(store, 0)
            ready.set()
            self.server.serve_forever(poll_interval=0.01)
            store.close()

        thread = threading.Thread(target=run)
        thread.start()
        ready.wait(5)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path, data=None, headers={"X-Crashcat": "1"}):
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        request = urllib.request.Request(
            url, data, headers if data is not None else {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def upload(self, text):
        return self.request("/add?name=week1.txt", text.encode())

    def test_upload_browse_and_reset(self):
        self.assertIn("No reports yet", self.request("/")[1])
        self.assertEqual(self.upload(block("r_1", *MOOD))[0], 200)
        home = self.request("/")[1]
        self.assertIn("week1.txt", home)
        link = home.split('href="/issue?')[1].split('"')[0]
        code, page = self.request("/issue?" + link)
        self.assertEqual(code, 200)
        self.assertIn("r_1", page)
        self.request("/reset", b"")
        self.assertIn("No reports yet", self.request("/")[1])

    def test_report_text_is_escaped(self):
        self.upload(block("r_1", "a.Error: <script>x</script>", "com.ex.A.run"))
        page = self.request("/")[1]
        self.assertNotIn("<script>x", page)
        self.assertIn("&lt;script&gt;x", page)

    def test_another_site_cannot_change_anything(self):
        self.assertEqual(self.request("/reset", b"", headers={})[0], 403)
        self.assertEqual(
            self.request("/reset", b"", headers={
                "X-Crashcat": "1", "Host": "evil.example"})[0], 403)

    def test_a_busy_port_is_refused(self):
        with self.assertRaises(OSError):
            make_server(None, self.server.server_port)

    def test_unknown_pages(self):
        self.assertEqual(self.request("/issue?id=CR-none&page=x")[0], 404)
        self.assertEqual(self.request("/../store.py")[0], 404)
