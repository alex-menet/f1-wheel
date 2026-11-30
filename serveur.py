"""
F1 WHEEL - serveur pour PC Windows
-----------------------------------
- Sert la webapp volant à l'iPhone en HTTPS (obligatoire sur iOS pour le gyroscope)
- Reçoit volant / pédales / boutons par WebSocket et pilote une manette Xbox 360 virtuelle (ViGEmBus)
- Écoute la télémétrie UDP de F1 25 (port 20777) et la renvoie à l'iPhone pour le tableau de bord

Lancement :  python serveur.py
"""

import asyncio
import datetime
import ipaddress
import json
import os
import socket
import ssl
import struct
import sys
import time

from aiohttp import web

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER_CERTS = os.path.join(ICI, "certs")
PORT_HTTPS = 8443          # la webapp
PORT_HTTP = 8080           # page d'installation du certificat
PORT_TELEMETRIE = 20777    # F1 25 > Réglages > Télémétrie > Port UDP
NOM_LOCAL = "f1wheel.local"  # adresse fixe annoncée sur le Wi-Fi (Bonjour/mDNS), même si l'IP change
SECURITE_MS = 500          # si plus de nouvelles du téléphone : pédales relâchées

# --------------------------------------------------------------------------
# Manette virtuelle
# --------------------------------------------------------------------------
try:
    import vgamepad as vg

    BOUTONS = {
        "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
        "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
        "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
        "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
        "LB": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
        "RB": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
        "LS": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
        "RS": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
        "START": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
        "BACK": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
        "UP": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
        "DOWN": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
        "LEFT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
        "RIGHT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
    }
    MANETTE_REELLE = True
except Exception as e:  # pas Windows, ou ViGEmBus absent
    vg = None
    BOUTONS = {k: k for k in ["A", "B", "X", "Y", "LB", "RB", "LS", "RS",
                              "START", "BACK", "UP", "DOWN", "LEFT", "RIGHT"]}
    MANETTE_REELLE = False
    ERREUR_MANETTE = e


class Manette:
    def __init__(self):
        global MANETTE_REELLE, ERREUR_MANETTE
        self.pad = None
        if MANETTE_REELLE:
            try:
                self.pad = vg.VX360Gamepad()
            except Exception as e:
                MANETTE_REELLE = False
                ERREUR_MANETTE = f"{e} - le pilote ViGEmBus ne répond pas : redémarre le PC, " \
                                 "sinon réinstalle ViGEmBus (github.com/nefarius/ViGEmBus/releases)"
        self.appuyes = set()
        self.dernier = {"st": 0.0, "th": 0.0, "br": 0.0}
        self.vibration = 0.0  # vibrations envoyées par le jeu (0..1)
        if self.pad:
            try:
                self.pad.register_notification(callback_function=self._vib)
            except Exception:
                pass

    def _vib(self, client, target, large_motor, small_motor, led_number, user_data):
        self.vibration = max(large_motor, small_motor) / 255.0

    def appliquer(self, st, th, br, boutons):
        st = max(-1.0, min(1.0, float(st)))
        th = max(0.0, min(1.0, float(th)))
        br = max(0.0, min(1.0, float(br)))
        boutons = {b for b in boutons if b in BOUTONS}
        self.dernier = {"st": st, "th": th, "br": br}
        if not self.pad:
            self.appuyes = boutons
            return
        self.pad.left_joystick_float(x_value_float=st, y_value_float=0.0)
        self.pad.right_trigger_float(value_float=th)
        self.pad.left_trigger_float(value_float=br)
        for b in boutons - self.appuyes:
            self.pad.press_button(button=BOUTONS[b])
        for b in self.appuyes - boutons:
            self.pad.release_button(button=BOUTONS[b])
        self.appuyes = boutons
        self.pad.update()

    def neutre(self):
        self.appliquer(0, 0, 0, set())


# --------------------------------------------------------------------------
# Télémétrie F1 25 (format UDP 2025 ; 2024/2023 compatibles pour ces champs)
# --------------------------------------------------------------------------
ENTETE = struct.Struct("<HBBBBBQfIIBB")  # 29 octets
TELEM_VOITURE = struct.Struct("<HfffBbHBBH")  # début de CarTelemetryData
STATUT_VOITURE = struct.Struct("<BBBBBfffHHBBHBBBbfffB")  # début de CarStatusData
ERS_MAX_J = 4_000_000.0


class Telemetrie(asyncio.DatagramProtocol):
    def __init__(self):
        self.etat = {}
        self.derniere_reception = 0.0
        self.temps_session = None
        self.derniere_avance = 0.0  # dernier moment où le chrono de session a avancé (= en piste)
        self.nb_paquets = 0
        self.nb_erreurs = 0
        self.formats = set()

    def datagram_received(self, data, addr):
        self.nb_paquets += 1
        if self.nb_paquets == 1:
            print(f"  Télémétrie : premières données reçues de {addr[0]}")
        try:
            self._lire(data)
        except Exception as e:
            self.nb_erreurs += 1
            if self.nb_erreurs in (1, 100):
                print(f"  Télémétrie : paquet illisible ({e}) - vérifie le format UDP dans le jeu")

    def _lire(self, d):
        if len(d) < ENTETE.size:
            return
        h = ENTETE.unpack_from(d, 0)
        fmt, pid, t_session, joueur = h[0], h[5], h[7], h[10]
        if fmt not in self.formats:
            self.formats.add(fmt)
            print(f"  Télémétrie : format UDP {fmt} détecté")
        if joueur >= 22:
            return
        maintenant = time.time()
        self.derniere_reception = maintenant
        if self.temps_session is not None and t_session != self.temps_session:
            self.derniere_avance = maintenant
        self.temps_session = t_session

        corps = len(d) - ENTETE.size
        taille = corps // 22  # taille d'une voiture (robuste aux changements de version)
        base = ENTETE.size + joueur * taille
        e = self.etat
        e["format"] = fmt

        if pid == 6:  # télémétrie voiture
            spd, thr, steer, brk, clutch, gear, rpm, drs, rev, _ = TELEM_VOITURE.unpack_from(d, base)
            surf = struct.unpack_from("<4B", d, base + 30)  # ordre : AR-G, AR-D, AV-G, AV-D
            e.update(spd=spd, gear=gear, rpm=rpm, drs=drs, rev=rev, tyreT=list(surf))
        elif pid == 2:  # données du tour
            last_ms, cur_ms = struct.unpack_from("<II", d, base)
            pos, lap = struct.unpack_from("<BB", d, base + 32)
            e.update(last=last_ms, cur=cur_ms, pos=pos, lap=lap)

            def ecart(b, off):
                ms, mn = struct.unpack_from("<HB", d, b + off)
                return ms + mn * 60000
            e["gapF"] = ecart(base, 14) if pos > 1 else None
            e["gapL"] = ecart(base, 17) if pos > 1 else None
            e["gapB"] = None
            for i in range(22):  # la voiture juste derrière : son écart avec la voiture devant = nous
                b = ENTETE.size + i * taille
                if i != joueur and struct.unpack_from("<B", d, b + 32)[0] == pos + 1:
                    e["gapB"] = ecart(b, 14)
                    break
        elif pid == 7:  # statut voiture
            v = STATUT_VOITURE.unpack_from(d, base)
            e.update(fuelLaps=round(v[7], 2), drsAllowed=v[11],
                     ers=round(min(1.0, v[19] / ERS_MAX_J), 3), ersMode=v[20],
                     pitLimiter=v[4], tyre=v[14], tyreAge=v[15], flag=v[16])
        elif pid == 10:  # dégâts : usure des pneus
            usure = struct.unpack_from("<4f", d, base)
            e["wear"] = [round(x, 1) for x in usure]
        elif pid == 1:  # session
            total = struct.unpack_from("<B", d, ENTETE.size + 3)[0]
            if 0 < total < 200:
                e["laps"] = total

    def instantane(self):
        maintenant = time.time()
        actif = (maintenant - self.derniere_reception) < 2.0
        return {"t": "tel", "ok": actif,
                "track": actif and (maintenant - self.derniere_avance) < 0.8,
                "ever": self.nb_paquets > 0, "rx": self.nb_paquets,
                **(self.etat if actif else {})}


# --------------------------------------------------------------------------
# Certificats HTTPS locaux (une autorité locale, à installer une fois sur l'iPhone)
# --------------------------------------------------------------------------
def ip_locale():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # aucun paquet envoyé
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def preparer_certificats(ip):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

    os.makedirs(DOSSIER_CERTS, exist_ok=True)
    ca_cle_f = os.path.join(DOSSIER_CERTS, "ca.key")
    ca_crt_f = os.path.join(DOSSIER_CERTS, "ca.crt")
    maintenant = datetime.datetime.now(datetime.timezone.utc)

    if os.path.exists(ca_cle_f) and os.path.exists(ca_crt_f):
        with open(ca_cle_f, "rb") as f:
            ca_cle = serialization.load_pem_private_key(f.read(), None)
        with open(ca_crt_f, "rb") as f:
            ca_crt = x509.load_pem_x509_certificate(f.read())
    else:
        ca_cle = ec.generate_private_key(ec.SECP256R1())
        nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "F1 Wheel - autorite locale"),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "F1 Wheel")])
        ca_crt = (x509.CertificateBuilder()
                  .subject_name(nom).issuer_name(nom)
                  .public_key(ca_cle.public_key())
                  .serial_number(x509.random_serial_number())
                  .not_valid_before(maintenant - datetime.timedelta(days=1))
                  .not_valid_after(maintenant + datetime.timedelta(days=3650))
                  .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                  .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                               content_commitment=False, key_encipherment=False,
                                               data_encipherment=False, key_agreement=False,
                                               encipher_only=False, decipher_only=False), critical=True)
                  .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_cle.public_key()), critical=False)
                  .sign(ca_cle, hashes.SHA256()))
        with open(ca_cle_f, "wb") as f:
            f.write(ca_cle.private_bytes(serialization.Encoding.PEM,
                                         serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
        with open(ca_crt_f, "wb") as f:
            f.write(ca_crt.public_bytes(serialization.Encoding.PEM))

    # Certificat du serveur : recréé à chaque lancement pour suivre l'IP actuelle du PC
    cle = ec.generate_private_key(ec.SECP256R1())
    noms = [x509.DNSName("localhost"), x509.DNSName(NOM_LOCAL),
            x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    if ip != "127.0.0.1":
        noms.append(x509.IPAddress(ipaddress.ip_address(ip)))
    crt = (x509.CertificateBuilder()
           .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ip)]))
           .issuer_name(ca_crt.subject)
           .public_key(cle.public_key())
           .serial_number(x509.random_serial_number())
           .not_valid_before(maintenant - datetime.timedelta(days=1))
           .not_valid_after(maintenant + datetime.timedelta(days=397))
           .add_extension(x509.SubjectAlternativeName(noms), critical=False)
           .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
           .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
           .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cle.public_key()), critical=False)
           .sign(ca_cle, hashes.SHA256()))
    crt_f = os.path.join(DOSSIER_CERTS, "serveur.crt")
    cle_f = os.path.join(DOSSIER_CERTS, "serveur.key")
    with open(crt_f, "wb") as f:
        f.write(crt.public_bytes(serialization.Encoding.PEM))
    with open(cle_f, "wb") as f:
        f.write(cle.private_bytes(serialization.Encoding.PEM,
                                  serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(crt_f, cle_f)
    return ctx, ca_crt_f


# --------------------------------------------------------------------------
# Code d'accès : empêche un autre appareil du même Wi-Fi (public) de piloter la manette
# --------------------------------------------------------------------------
def code_acces():
    import secrets
    os.makedirs(DOSSIER_CERTS, exist_ok=True)
    f = os.path.join(DOSSIER_CERTS, "code.txt")
    if os.path.exists(f):
        with open(f) as fh:
            c = fh.read().strip()
        if c.isdigit() and len(c) == 4:
            return c
    c = f"{secrets.randbelow(10000):04d}"
    with open(f, "w") as fh:
        fh.write(c)
    return c


# --------------------------------------------------------------------------
# Adresse fixe f1wheel.local (l'iPhone la trouve tout seul, quelle que soit l'IP du PC)
# --------------------------------------------------------------------------
async def annoncer_nom_local(ip):
    try:
        from zeroconf import ServiceInfo
        from zeroconf.asyncio import AsyncZeroconf
        zc = AsyncZeroconf(interfaces=[ip])
        info = ServiceInfo("_https._tcp.local.", "F1 Wheel._https._tcp.local.",
                           addresses=[socket.inet_aton(ip)], port=PORT_HTTPS,
                           server=NOM_LOCAL + ".")
        await asyncio.wait_for(zc.async_register_service(info, allow_name_change=True), 10)
        return zc
    except Exception as e:
        print(f"  (adresse {NOM_LOCAL} indisponible : {e})")
        return None


# --------------------------------------------------------------------------
# Serveur web
# --------------------------------------------------------------------------
def page_installation(ip):
    return f"""<!doctype html><html lang=fr><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>F1 Wheel - installation</title>
<style>body{{font-family:-apple-system,sans-serif;background:#0b0b0d;color:#eee;padding:22px;line-height:1.5}}
a.b{{display:block;background:#e10600;color:#fff;text-align:center;padding:16px;border-radius:12px;
text-decoration:none;font-weight:700;margin:18px 0}}li{{margin:8px 0}}code{{color:#ff5a4f}}</style>
<h2>F1 Wheel : installation (une seule fois)</h2>
<ol>
<li>Touche le bouton rouge ci-dessous, puis <b>Autoriser</b>.</li>
<a class=b href="/ca.crt">1. Télécharger le certificat</a>
<li>Ouvre <b>Réglages</b> &gt; <b>Profil téléchargé</b> (en haut) &gt; <b>Installer</b>.</li>
<li>Puis <b>Réglages &gt; Général &gt; Informations &gt; Réglages des certificats</b> :
active <b>F1 Wheel - autorite locale</b>.</li>
<li>Ouvre ensuite le volant :</li>
</ol>
<a class=b href="https://{NOM_LOCAL}:{PORT_HTTPS}/">2. Ouvrir le volant</a>
<p>Si le bouton 2 ne s'ouvre pas (certains Wi-Fi publics bloquent les adresses .local) :
<a style="color:#ff5a4f" href="https://{ip}:{PORT_HTTPS}/">ouvrir avec l'adresse IP</a>
(à refaire si l'IP du PC change).</p>
<p>Puis dans Safari : bouton Partager &gt; <b>Sur l'écran d'accueil</b>. Avec l'adresse <code>{NOM_LOCAL}</code>,
l'icône marche partout, même quand l'IP du PC change.</p>
"""


async def main():
    ip = ip_locale()
    CODE = code_acces()
    ssl_ctx, ca_crt_f = preparer_certificats(ip)
    mdns = {"zc": None}

    async def _annoncer():
        mdns["zc"] = await annoncer_nom_local(ip)
        if mdns["zc"]:
            print(f"  Adresse fixe active : https://{NOM_LOCAL}:{PORT_HTTPS}")
    tache_mdns = asyncio.create_task(_annoncer())
    manette = Manette()
    telem = Telemetrie()
    clients = set()
    dernier_msg = {"t": time.time()}

    loop = asyncio.get_running_loop()

    def gestion_erreurs(loop, ctx):
        # Windows : un téléphone qui coupe la connexion brutalement n'est pas une vraie erreur
        if isinstance(ctx.get("exception"), (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        loop.default_exception_handler(ctx)
    loop.set_exception_handler(gestion_erreurs)
    try:
        await loop.create_datagram_endpoint(lambda: telem, local_addr=("0.0.0.0", PORT_TELEMETRIE))
        telem_ok = True
    except OSError:
        telem_ok = False

    async def index(request):
        print(f"  Page du volant demandée par {request.remote} (adresse : {request.host})")
        return web.FileResponse(os.path.join(ICI, "index.html"),
                                headers={"Cache-Control": "no-cache"})

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=5, compress=False)
        await ws.prepare(request)
        local = request.remote in ("127.0.0.1", "::1") and not os.environ.get("F1WHEEL_TEST")
        if not local and request.query.get("code") != CODE:
            print(f"  Connexion refusée ({request.remote}) : code d'accès absent ou faux")
            await ws.send_json({"t": "auth", "ok": False})
            await ws.close()
            return ws
        clients.add(ws)
        print(f"  iPhone connecté ({request.remote})")
        await ws.send_json({"t": "hello", "pad": MANETTE_REELLE, "ip": ip,
                            "telPort": telem_ok, "nom": NOM_LOCAL if mdns["zc"] else None})
        try:
            async for msg in ws:
                if msg.type != web.WSMsgType.TEXT:
                    continue
                m = json.loads(msg.data)
                if m.get("t") == "s":
                    manette.appliquer(m.get("st", 0), m.get("th", 0), m.get("br", 0), m.get("b", []))
                    dernier_msg["t"] = time.time()
                elif m.get("t") == "ping":
                    await ws.send_json({"t": "pong", "id": m.get("id")})
        finally:
            clients.discard(ws)
            if not clients:
                manette.neutre()
            print("  iPhone déconnecté")
        return ws

    async def ca(_):
        return web.FileResponse(ca_crt_f, headers={
            "Content-Type": "application/x-x509-ca-cert",
            "Content-Disposition": 'attachment; filename="f1wheel-ca.crt"'})

    async def installation(_):
        return web.Response(text=page_installation(ip), content_type="text/html")

    app = web.Application()
    app.add_routes([web.get("/", index), web.get("/ws", ws_handler), web.get("/ca.crt", ca)])
    app_http = web.Application()
    app_http.add_routes([web.get("/", installation), web.get("/ca.crt", ca)])

    r1 = web.AppRunner(app, access_log=None)
    r2 = web.AppRunner(app_http, access_log=None)
    await r1.setup()
    await r2.setup()
    await web.TCPSite(r1, "0.0.0.0", PORT_HTTPS, ssl_context=ssl_ctx).start()
    await web.TCPSite(r2, "0.0.0.0", PORT_HTTP).start()

    print("=" * 62)
    print("  F1 WHEEL - serveur prêt")
    print(f"  CODE D'ACCÈS pour l'iPhone : {CODE}")
    print("=" * 62)
    if MANETTE_REELLE:
        print("  Manette Xbox virtuelle : OK")
    else:
        print("  Manette Xbox virtuelle : INDISPONIBLE (mode test)")
        print(f"    -> {ERREUR_MANETTE}")
        print("    -> Sous Windows : pip install vgamepad (installe ViGEmBus)")
    print(f"  Télémétrie F1 25      : {'écoute port ' + str(PORT_TELEMETRIE) if telem_ok else 'port déjà utilisé !'}")
    print()
    print(f"  Première fois, sur l'iPhone :  http://{ip}:{PORT_HTTP}")
    print(f"  Ensuite, le volant :           https://{NOM_LOCAL}:{PORT_HTTPS}   (adresse fixe)")
    print(f"                       ou        https://{ip}:{PORT_HTTPS}")
    try:
        import qrcode
        q = qrcode.QRCode(border=1)
        q.add_data(f"http://{ip}:{PORT_HTTP}")
        q.print_ascii(invert=True)
    except Exception:
        pass
    print("  (Ctrl+C pour arrêter)")

    # Boucle : sécurité + envoi de la télémétrie à ~20 Hz
    while True:
        await asyncio.sleep(0.05)
        if clients and time.time() - dernier_msg["t"] > SECURITE_MS / 1000:
            manette.neutre()
        if clients:
            data = json.dumps({**telem.instantane(), "rb": round(manette.vibration, 2)})
            for ws in list(clients):
                try:
                    await ws.send_str(data)
                except Exception:
                    clients.discard(ws)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nArrêt.")
