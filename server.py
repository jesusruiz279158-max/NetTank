import socket, threading, json
from http.server import BaseHTTPRequestHandler, HTTPServer

jugadores = {} # {nombre: {"x":100, "y":100, "ang":0, "pts":0, "eq":"AZUL", "seq":-1}}
clientes_tcp, clientes_udp, historial = [], {}, []
SPAWNS = [(80,80,"AZUL"), (620,420,"ROJO"), (80,420,"AZUL"), (620,80,"ROJO")]

def tcp_cliente(conn, addr):
    nombre = ""
    try:
        while data := conn.recv(1024).decode():
            for linea in data.strip().split("\n"):
                msg = json.loads(linea)
                if msg["t"] == "JOIN" and len(jugadores) < 4:
                    nombre = msg["n"]
                    x, y, eq = SPAWNS[len(jugadores)]
                    jugadores[nombre] = {"x":x, "y":y, "ang":0, "pts":0, "eq":eq, "seq":-1}
                    clientes_tcp.append(conn)
                    conn.sendall((json.dumps({"t":"OK", "d":jugadores[nombre]}) + "\n").encode())
                elif msg["t"] == "HIT":
                    jugadores[msg["de"]]["pts"] += 1
                    historial.append(f"{msg['de']} golpeó a {msg['a']} (Pts: {jugadores[msg['de']]['pts']})")
                for c in clientes_tcp: c.sendall((json.dumps({"t":"SYNC", "j":jugadores}) + "\n").encode())
    except: pass
    finally:
        jugadores.pop(nombre, None); clientes_udp.pop(nombre, None)
        if conn in clientes_tcp: clientes_tcp.remove(conn)
        conn.close()

def iniciar_tcp():
    s = socket.socket(); s.bind(("0.0.0.0", 5000)); s.listen()
    while True: threading.Thread(target=tcp_cliente, args=s.accept(), daemon=True).start()

def iniciar_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", 5001))
    while True:
        data, addr = s.recvfrom(2048)
        p = json.loads(data.decode())
        if p["n"] in jugadores:
            j = jugadores[p["n"]]
            if p["seq"] <= j["seq"]: print(f"[UDP] Desordenado: {p['n']}"); continue
            if j["seq"] != -1 and p["seq"] > j["seq"] + 1: print(f"[UDP] Pérdida: {p['n']}")
            j.update({"x":p["x"], "y":p["y"], "ang":p["ang"], "seq":p["seq"]})
            clientes_udp[p["n"]] = addr
        out = json.dumps(jugadores).encode()
        for dest in list(clientes_udp.values()): s.sendto(out, dest)

class Web(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-type", "text/html; charset=utf-8"); self.end_headers()
        self.wfile.write(("<h1>Historial NetTank</h1><ul>" + "".join(f"<li>{h}</li>" for h in historial) + "</ul>").encode())
    def log_message(self, *a): pass

threading.Thread(target=iniciar_tcp, daemon=True).start()
threading.Thread(target=iniciar_udp, daemon=True).start()
print("Servidor listo -> TCP:5000 | UDP:5001 | HTTP:8080")
HTTPServer(("0.0.0.0", 8080), Web).serve_forever()

