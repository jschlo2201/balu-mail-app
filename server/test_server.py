"""Kurztest für den Webseiten-Modus (läuft auf GitHub bei jedem Bau)."""
import http.client, json, os, re, subprocess, sys, tempfile, time
home = tempfile.mkdtemp(); env = dict(os.environ, HOME=home, BALU_AUTHY_PROXY="127.0.0.1")
app = os.path.join(os.path.dirname(__file__), "..", "app", "balumail.py")
out = subprocess.run([sys.executable, app, "--server-setup"], input="TestPasswort123\nTestPasswort123\n", env=env, capture_output=True, text=True).stdout
secret = re.search(r"secret=([A-Z2-7]+)", out).group(1)
p = subprocess.Popen([sys.executable, app, "--server", "--port", "8099", "--host", "127.0.0.1"], env=env)
time.sleep(3)
sys.path.insert(0, os.path.dirname(app)); sys.argv = ["x", "--server"]
import balumail as bm
def req(m, path, body=None, h=None, ck=None):
    c = http.client.HTTPConnection("127.0.0.1", 8099, timeout=30); h = dict(h or {})
    if body is not None: h["Content-Type"] = "application/json"; body = json.dumps(body)
    if ck: h["Cookie"] = ck
    c.request(m, path, body, h); r = c.getresponse(); return r.status, r.getheader("Set-Cookie"), r.read()
try:
    assert b"Bitte melden Sie sich an" in req("GET", "/")[2], "Anmeldeseite fehlt"
    assert req("GET", "/api/info", h={"X-Token": "x"})[0] == 401, "API ohne Anmeldung offen"
    assert req("POST", "/login", {"password": "falsch", "code": "000000"}, {"X-Requested-With": "BaluMail"})[0] == 401
    st, ck, _ = req("POST", "/login", {"password": "TestPasswort123", "code": bm.totp_code(secret, int(time.time() // 30))}, {"X-Requested-With": "BaluMail"})
    assert st == 200 and ck, "Anmeldung fehlgeschlagen"
    ck = ck.split(";")[0]
    tok = re.search(rb'BM_TOKEN = "([^"]+)"', req("GET", "/", ck=ck)[2]).group(1).decode()
    assert json.loads(req("GET", "/api/info", h={"X-Token": tok}, ck=ck)[2])["server"] is True
    assert req("POST", "/api/accounts/save", {"name": "T", "email": "t@example.org", "imap_host": "i", "smtp_host": "s", "password": "GeheimXYZ"}, {"X-Token": tok}, ck)[0] == 200
    raw = open(os.path.join(home, ".balu-mail", "konten.json")).read()
    assert "GeheimXYZ" not in raw and '"vault:' in raw, "Passwort nicht verschlüsselt"
    assert req("POST", "/api/quit", {}, {"X-Token": tok}, ck)[0] == 403
    # eingebettete Bilder: Adresse trägt Platzhalter, mit Sitzungsschlüssel erlaubt, ohne abgelehnt
    mime = (b"MIME-Version: 1.0\r\nSubject: x\r\nContent-Type: multipart/related; boundary=B\r\n\r\n--B\r\nContent-Type: text/html\r\n\r\n"
            b"<img src=\"cid:bild1\">\r\n--B\r\nContent-Type: image/png\r\nContent-ID: <bild1>\r\nContent-Transfer-Encoding: base64\r\n\r\niVBORw0KGgo=\r\n--B--\r\n")
    html = bm.build_message("a1", "INBOX", 5, mime, [])["html"]
    m_url = re.search(r'src="(/api/attachment\?[^"]+)"', html).group(1)
    assert "t=__BMT__" in m_url, "Platzhalter fehlt: " + m_url
    assert req("GET", m_url.replace("__BMT__", tok), ck=ck)[0] != 401, "Bild mit Sitzungsschlüssel abgelehnt"
    assert req("GET", m_url, ck=ck)[0] == 401, "Bild ohne gültigen Schlüssel erlaubt"
    # Mailtext mit „Content-Disposition: inline“ (z. B. Google Groups) ist kein Anhang; echte Anhänge bleiben samt Nummer
    teil = lambda typ, kopf, inhalt: f"--B\r\nContent-Type: {typ}\r\n{kopf}\r\n{inhalt}\r\n"
    inl = "Content-Disposition: inline\r\n"
    def namen(art, *teile):
        roh = (f"MIME-Version: 1.0\r\nSubject: x\r\nContent-Type: multipart/{art}; boundary=B\r\n\r\n" + "".join(teile) + "--B--\r\n").encode()
        m = bm.build_message("a1", "INBOX", 5, roh, []); return m, [a["name"] for a in m["attachments"]], roh
    m, n, _ = namen("alternative", teil("text/plain", inl, "Klartext"), teil("text/html", inl + "Content-ID: <k1>\r\n", "<p>Schick</p>"))
    assert n == [] and "Schick" in m["html"] and "Klartext" in m["text"], "Mailtext als Anhang angezeigt: " + str(n)
    m, n, roh = namen("mixed", teil("text/plain", inl, "Klartext"), teil("text/plain", 'Content-Disposition: attachment; filename="notiz.txt"\r\n', "Notiz"),
                      teil("text/plain", inl, "Fusszeile"))
    assert n == ["notiz.txt", "eingebettet-2.txt"] and "Klartext" in m["html"], "Anhangliste falsch: " + str(n)
    assert bm.get_attachment(roh, m["attachments"][0]["idx"])[1:] == ("notiz.txt", b"Notiz"), "falscher Anhang geliefert"
    # Authy: fremder Benutzer zählt nicht, richtiger Benutzer braucht keinen Code und kommt danach direkt hinein
    au = {"X-Requested-With": "BaluMail", "X-Auth-User": "jschlo2201"}
    assert req("POST", "/login", {"password": "TestPasswort123", "code": ""}, dict(au, **{"X-Auth-User": "fremd"}))[0] == 401, "fremder Authy-Benutzer akzeptiert"
    st, ck2, _ = req("POST", "/login", {"password": "TestPasswort123", "code": ""}, au)
    assert st == 200 and ck2, "Anmeldung mit Authy ohne Code fehlgeschlagen"
    st, ck3, _ = req("GET", "/", h={"X-Auth-User": "jschlo2201"})
    assert st == 302 and ck3, "Authy-Anmeldung führt nicht direkt hinein"
    assert req("GET", "/", h={"X-Auth-User": "fremd"})[0] == 200, "fremder Benutzer kommt direkt hinein"
    # Namen mit Komma („Müller, Hans <h@x.de>“) sind ein Empfänger – sonst lehnt GMX mit 554 ab
    import email, email.policy
    for txt, soll in (("Muster, Max - VG X <m@x.de>", [("Muster, Max - VG X", "m@x.de")]),
                      ('"Muster, Max" <m@x.de>, a@x.de; Müller, Jörg <j@x.de>', [("Muster, Max", "m@x.de"), ("", "a@x.de"), ("Müller, Jörg", "j@x.de")])):
        assert bm.recipients({"to": txt}) == [e for _, e in soll], "Empfänger falsch zerlegt"
        kopf = email.message_from_bytes(bm.make_email({"email": "t@x.de"}, {"to": txt}).as_bytes(), policy=email.policy.default)["To"]
        assert [(x.display_name, x.addr_spec) for x in kopf.addresses] == soll and not kopf.defects, "An-Zeile nicht normgerecht"
    try: bm.recipients({"to": "a@x.de, Muster"}); raise SystemExit("ungültige Adresse akzeptiert")
    except ValueError: pass
    print("WEBSEITEN-MODUS OK")
finally:
    p.terminate()
