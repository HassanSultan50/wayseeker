"""web.py: an advert arrives word for word, nothing about the person goes out, and a page that cannot be read says why. No test opens the internet."""
import contextlib
import gzip
import io
import json
import ssl
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import REPO, Folder, pymupdf  # noqa: E402

sys.path.insert(0, str(REPO / "scripts" / "lib"))
import packs  # noqa: E402
import web  # noqa: E402

NOBODY = {"name": "", "first": "", "last": "", "email": "ines.goncalves@example.org", "phone": "+358 00 555 0123"}
JOB = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Payroll Specialist &amp; Trainer", "datePosted": "2027-03-01", "validThrough": "2027-03-31",
       "employmentType": ["FULL_TIME"], "hiringOrganization": {"@type": "Organization", "name": "Aurora Têxtil Oy"},
       "jobLocation": {"@type": "Place", "address": {"addressLocality": "Tampere", "addressCountry": {"name": "Finland"}}},
       "description": "<p>You run the monthly payroll of three laundries.</p><ul><li>You answer the questions of our employees.</li><li>You take part in the tests of the new system.</li></ul>"
                      "<p>" + "We wash the clothes of hospitals every night. " * 8 + "</p>"}
ADVERT = ("<!DOCTYPE html><html><head><title>Payroll Specialist</title><style>p {color: red}</style><script>var secret = 1;</script>"
          f"<script type=\"application/ld+json\">{json.dumps({'@graph': [{'@type': 'WebSite'}, JOB]})}</script></head><body><nav><a href='/'>All our jobs</a></nav>"
          "<h1>Payroll Specialist</h1><p>You run the monthly payroll of three laundries.</p><p>Questions? Marja Korpi, 040 000 0000</p></body></html>")


def answer(text: str, kind: str = "text/html"):
    return mock.patch.object(web, "fetch", return_value=(kind, text))


class Words(unittest.TestCase):
    def test_an_advert_comes_from_its_data_and_the_rest_of_the_page_follows(self):
        with answer(ADVERT):
            text = web.page("https://example.com/jobs/1")
        for part in ("Payroll Specialist & Trainer\nEmployer: Aurora Têxtil Oy\nPlace: Tampere, Finland\nType: FULL_TIME\nPosted: 2027-03-01\nCloses: 2027-03-31\n",
                     "\n- You answer the questions of our employees.\n", "## Also on the page", "Marja Korpi, 040 000 0000"):
            self.assertIn(part, text)
        self.assertEqual(text.count("You run the monthly payroll"), 1, "the page repeats the advert, the text does not")
        for part in ("secret", "color", "All our jobs", "JobPosting"):
            self.assertNotIn(part, text)

    def test_two_adverts_on_one_page_are_a_list_and_no_advert(self):
        with answer(ADVERT.replace("</head>", f"<script type='application/ld+json'>{json.dumps(JOB)}</script></head>").replace("</body>", "<p>" + "One more job. " * 40 + "</p></body>")):
            self.assertNotIn("Employer: Aurora", web.page("https://example.com/jobs"))

    def test_a_page_without_data_and_one_that_never_closes_its_menu(self):
        for open_menu in ("", "<nav><ul><li>Menu"):
            with answer(f"<body>{open_menu}<h1>Nurse</h1><div>" + "<p>Night shifts &ndash; every third week.</p>" * 200 + "</div></body>"):
                self.assertIn("Night shifts – every third week.", web.page("https://example.com/jobs/2"))

    def test_a_page_that_needs_a_browser_says_so(self):
        for html in ("<body><div id='app'></div></body>", "<body>" + "<p>{{job.title}} {{job.text}} is loading, please wait</p>" * 20 + "</body>"):
            with answer(html), self.assertRaisesRegex(web.CannotRead, "only in a browser"):
                web.page("https://example.com/jobs/3")
        with answer("%PDF-1.7 ..."), self.assertRaisesRegex(web.CannotRead, "PDF"):
            web.page("https://example.com/advert.pdf")

    def test_an_answer_in_json_becomes_lines(self):
        data = {"id": "x1", "position": {"title": {"fi": "Palkanlaskija"}, "description": "Ensimmäinen rivi\nToinen rivi " + "ja paljon muuta " * 30}, "published": 1798020056054, "open": True}
        with answer(json.dumps(data), "application/json") as fetched:
            text = web.page("https://tyomarkkinatori.fi/henkiloasiakkaat/avoimet-tyopaikat/6f1e1520-4038-4b31-8ddd-4be75116484f/fi")
        self.assertEqual(fetched.call_args[0][0], "https://tyomarkkinatori.fi/api/jobposting-new/v1/public/jobpostings/6f1e1520-4038-4b31-8ddd-4be75116484f")
        for part in ("title: Palkanlaskija", "description:\nEnsimmäinen rivi\nToinen rivi", "published: 2026-12-23"):
            self.assertIn(part, text)
        self.assertNotIn("x1", text)


class Address(unittest.TestCase):
    def test_only_the_public_web_and_nothing_about_the_person(self):
        with mock.patch.object(web.settings, "person", return_value=NOBODY):
            for bad in ("localhost:8000/x", "http://localhost:8000/x", "http://127.0.0.1/", "http://192.168.1.1/admin", "http://printer.local/", "file:///etc/hosts", "https://{}@example.com/".format("me:word"),
                        "https://www.linkedin.com/jobs/view/1", "https://lnkd.in/p/abc", "https://example.com/?mail=Ines.Goncalves%40example.org", "https://example.com/?tel=%2B358-00-555-0123"):
                with self.assertRaises(web.CannotRead, msg=bad):
                    web.check_address(bad)
            for good, sent in (("https://example.com/jobs?id=5&lang=en", "https://example.com/jobs?id=5&lang=en"), (" https://example.fi/työ paikat/ä%20b#top ", "https://example.fi/ty%C3%B6%20paikat/%C3%A4%20b"),
                               ("https://bücher.example/a", "https://xn--bcher-kva.example/a")):
                self.assertEqual(web.check_address(good), sent)


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        body, headers = "Lønn og ansatte".encode("latin-1"), {"Content-Type": "text/html; charset=ISO-8859-1"}
        if self.path == "/packed":
            body, headers = gzip.compress("Lønn".encode("utf-8")), {"Content-Type": "text/html", "Content-Encoding": "gzip"}
        self.send_response(404 if self.path == "/gone" else 429 if self.path == "/slow" else 200)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Request(unittest.TestCase):
    def test_letters_packed_pages_and_plain_reasons(self):
        server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        here = f"http://127.0.0.1:{server.server_port}"
        try:
            with mock.patch.object(web, "check_address", side_effect=str), mock.patch.dict("os.environ", {"no_proxy": "*"}):
                self.assertEqual(web.fetch(here + "/")[1], "Lønn og ansatte")
                self.assertEqual(web.fetch(here + "/packed")[1], "Lønn")
                for path, says in (("/gone", "closed"), ("/slow", "leave this site alone")):
                    with self.assertRaisesRegex(web.CannotRead, says):
                        web.fetch(here + path)
        finally:
            server.shutdown()
            server.server_close()

    def test_a_certificate_that_python_does_not_know_is_a_case_for_curl(self):
        unknown = URLError(ssl.SSLCertVerificationError(1, "unable to get local issuer certificate"))
        with mock.patch.object(web, "_python", side_effect=unknown), mock.patch.object(web.shutil, "which", return_value="curl"), \
                mock.patch.object(web, "_curl", return_value=(200, "text/html", "", b"read")) as other:
            self.assertEqual(web.fetch("https://example.com/")[1], "read")
            self.assertEqual(other.call_count, 1)
        with mock.patch.object(web, "_python", side_effect=URLError("no route to host")), mock.patch.object(web, "_curl") as other, self.assertRaisesRegex(web.CannotRead, "no route"):
            web.fetch("https://example.com/")
        self.assertEqual(other.call_count, 0)


class Command(unittest.TestCase):
    def call(self, *args) -> tuple:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = web.main([str(a) for a in args])
        return code, out.getvalue()

    def test_an_advert_is_kept_once_with_its_address_on_top(self):
        with tempfile.TemporaryDirectory(prefix="folder of Inês ") as name, mock.patch.object(web.paths, "ROOT", Path(name).resolve()), answer(ADVERT):
            place, link = "cvs/aurora-textil/payroll-specialist/posting.md", "https://example.com/jobs/1"
            code, said = self.call("page", link, "--out", place, "--source", "duunitori")
            self.assertEqual(code, 0, said)
            saved = Path(name) / place
            text = saved.read_text(encoding="utf-8")
            self.assertTrue(text.startswith(f"{link} | saved 20") and " | source: duunitori\n\nPayroll Specialist" in text, text[:200])
            self.assertEqual(packs.posting_url(saved.parent), link)
            for wrong, says in ((place, "never changed"), ("cvs/Aurora Textil/Payroll/posting.md", "folders"), ("master-cv/master-cv-v1.md", "--out is"), ("state/tmp/../../x.md", "--out is")):
                with self.assertRaisesRegex(web.paths.PipelineError, says):
                    self.call("page", link, "--out", wrong)
            self.assertEqual(self.call("page", link, "--out", "state/tmp/page.txt")[0], 0)

    def test_the_two_public_services(self):
        eures = {"numberRecords": 71, "jvs": [{"id": "Ab1", "title": "Contabilista", "creationDate": 1798020056054, "employer": {"name": "Exemplo, Lda."}, "locationMap": {"PT": ["PT17", None]}},
                                              {"id": "Ab2", "title": "Técnico de contas", "creationDate": 1798020056054, "employer": None, "locationMap": {"PT": [None]}}]}
        with answer(json.dumps(eures), "application/json") as asked:
            code, said = self.call("eures", "--term", "contabilista", "--country", "PT", "--days", "3")
        self.assertEqual(code, 0)
        self.assertIn("2026-12-23 | Contabilista | Exemplo, Lda. | PT17 | https://europa.eu/eures/portal/jv-se/jv-details/Ab1?lang=en", said)
        self.assertIn("Técnico de contas | employer not named | no place", said)
        body = asked.call_args[0][1]
        self.assertEqual((body["locationCodes"], body["publicationPeriod"], body["keywords"][0]["keyword"]), (["pt"], "LAST_THREE_DAYS", "contabilista"))
        finnish = {"totalElements": 1, "content": [{"id": "6f1e", "title": {"fi": "Palkanlaskija"}, "publishDate": "2026-12-23T10:00:56Z", "applicationPeriodEndDate": "2027-01-11T14:00:00Z",
                                                    "employer": {"name": "", "ownerName": {"fi": "Esimerkin kaupunki"}}, "location": {"municipalities": [{"label": {"fi": "Vantaa", "en": "Vantaa"}}]}}]}
        with answer(json.dumps(finnish), "application/json"):
            self.assertIn("2026-12-23 | Palkanlaskija | Esimerkin kaupunki | Vantaa | closes 2027-01-11 | https://tyomarkkinatori.fi/henkiloasiakkaat/avoimet-tyopaikat/6f1e/fi", self.call("tyomarkkinatori", "--term", "palkanlaskija")[1])

    def test_a_refusal_is_a_sentence_and_no_crash(self):
        with mock.patch.object(web, "fetch", side_effect=web.CannotRead("the site does not want to be read by a program (403)")):
            self.assertEqual(self.call("page", "https://example.com/"), (1, "NOT READ: the site does not want to be read by a program (403)\n"))
        with answer("<html>maintenance</html>"):
            self.assertEqual(self.call("eures", "--term", "nurse", "--country", "de")[0], 1)
        self.assertEqual(self.call("eures", "--term", "nurse", "--country", "Germany")[0], 2)


class PdfText(Folder):
    built = True

    def test_the_text_of_a_pdf_without_a_program_line(self):
        self.assertIsNotNone(pymupdf)
        self.ok("lib/text_tools.py", "pdf", "cvs/aurora-textil/payroll-specialist/cv.pdf", says="1 page(s)")
        self.refused("lib/text_tools.py", "pdf", "cvs/nobody/cv.pdf", code=2, says="does not exist")


if __name__ == "__main__":
    unittest.main()
