import socket, threading, json
from http.server import BaseHTTPRequestHandler, HTTPServer

jugadores = {} # {nombre: {"x":100, "y":100, "ang":0, "pts":0, "eq":"AZUL", "seq":-1}}
clientes_tcp, clientes_udp, historial = [], {}, []
SPAWNS = [(80,80,"AZUL"), (620,420,"ROJO"), (80,420,"AZUL"), (620,80,"ROJO")]
stats_udp = {"recibidos": 0, "perdidos": 0, "desordenados": 0}

def tcp_cliente(conn, addr):
    nombre = ""
    try:
        while data := conn.recv(1024).decode():
            for linea in data.strip().split("\n"):
                if not linea:
                    continue
                msg = json.loads(linea)
                if msg["t"] == "JOIN" and len(jugadores) < 4:
                    nombre = msg["n"]
                    x, y, eq = SPAWNS[len(jugadores)]
                    jugadores[nombre] = {"x":x, "y":y, "ang":0, "pts":0, "eq":eq, "seq":-1}
                    clientes_tcp.append(conn)
                    print(f"[TCP] Jugador conectado: {nombre} desde {addr}")
                    conn.sendall((json.dumps({"t":"OK", "d":jugadores[nombre]}) + "\n").encode())
                elif msg["t"] == "HIT":
                    if msg["de"] in jugadores and msg["a"] in jugadores:
                        jugadores[msg["de"]]["pts"] += 1
                        historial.append(f"{msg['de']} golpeó a {msg['a']} (Pts: {jugadores[msg['de']]['pts']})")
                        print(f"[TCP] Impacto registrado: {msg['de']} -> {msg['a']}")
                elif msg["t"] == "SHOOT":
                    # Reenviar el disparo a todos los demás clientes excepto al que disparó
                    for c in list(clientes_tcp):
                        if c != conn:
                            try:
                                c.sendall((json.dumps(msg) + "\n").encode())
                            except OSError:
                                if c in clientes_tcp:
                                    clientes_tcp.remove(c)

                #Sincronizar estado crítico con todos los clientes conectados       
                for c in list(clientes_tcp):
                    try:
                        c.sendall((json.dumps({"t": "SYNC", "j": jugadores}) + "\n").encode())
                    except OSError:
                        if c in clientes_tcp:
                            clientes_tcp.remove(c)
    except (ConnectionResetError, json.JSONDecodeError, OSError) as e:
        print(f"[TCP] Error o desconexión con {nombre or addr}: {e}")
    finally:
        if nombre:
            print(f"[TCP] Jugador desconectado: {nombre}")
        jugadores.pop(nombre, None)
        clientes_udp.pop(nombre, None)
        if conn in clientes_tcp:
            clientes_tcp.remove(conn)
        conn.close()

def iniciar_tcp():
    s = socket.socket(); s.bind(("0.0.0.0", 5000)); s.listen()
    while True: threading.Thread(target=tcp_cliente, args=s.accept(), daemon=True).start()

def iniciar_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", 5001))
    while True:
        try:
            data, addr = s.recvfrom(2048)
            p = json.loads(data.decode())
            nombre = p.get("n")
            if nombre in jugadores:
                if nombre not in clientes_udp:
                    print(f"[UDP] Primer paquete recibido de {nombre} desde {addr}")
                j = jugadores[nombre]
                if p["seq"] <= j["seq"]:
                    continue
                j.update({"x": p["x"], "y": p["y"], "ang": p["ang"], "seq": p["seq"]})
                clientes_udp[nombre] = addr

            out = json.dumps(jugadores).encode()
            for dest in list(clientes_udp.values()):
                s.sendto(out, dest)
        except Exception as e:
            print(f"[UDP] Error procesando datagrama: {e}")

class Web(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()

        filas_jugadores = ""
        for nombre, j in jugadores.items():
            color = "#3c8cff" if j["eq"] == "AZUL" else "#eb4646"
            filas_jugadores += (
                f"<tr><td><b>{nombre}</b></td>"
                f"<td style='color:{color}'><b>{j['eq']}</b></td>"
                f"<td>{j['pts']}</td>"
                f"<td>({int(j['x'])}, {int(j['y'])})</td></tr>"
            )

        items_historial = "".join(f"<li>{h}</li>" for h in reversed(historial[-15:]))

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta http-equiv="refresh" content="2">
            <title>Panel de Monitoreo - NetTank</title>
            <style>
                body {{ font-family: Arial, sans-serif; background: #1e1e23; color: #f0f0f0; padding: 20px; }}
                table {{ border-collapse: collapse; width: 60%; margin-bottom: 20px; }}
                th, td {{ border: 1px solid #444; padding: 8px; text-align: left; }}
                th {{ background: #2c2c34; }}
                .card {{ background: #2c2c34; padding: 12px; border-radius: 6px; margin-bottom: 15px; width: 60%; }}
            </style>
        </head>
        <body>
            <h1>Panel de Monitoreo en Vivo - NetTank (HTTP :8080)</h1>
            <div class="card">
                <b>Estado de Red:</b> TCP :5000 (Activo) | UDP :5001 (Activo) | HTTP :8080 (Activo)<br>
                <b>Métricas UDP:</b> Recibidos: {stats_udp['recibidos']} | 
                Perdidos: {stats_udp['perdidos']} | 
                Desordenados: {stats_udp['desordenados']}
            </div>
            <h2>Tabla de Posiciones ({len(jugadores)}/4 jugadores)</h2>
            <table>
                <tr><th>Jugador</th><th>Equipo</th><th>Puntos</th><th>Posición</th></tr>
                {filas_jugadores if filas_jugadores else "<tr><td colspan='4'>Esperando jugadores...</td></tr>"}
            </table>
            <h2>Últimos Eventos de Combate (TCP HIT)</h2>
            <ul>{items_historial if items_historial else "<li>Sin impactos registrados</li>"}</ul>
        </body>
        </html>
        """
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, *a):
        pass

threading.Thread(target=iniciar_tcp, daemon=True).start()
threading.Thread(target=iniciar_udp, daemon=True).start()
print("Servidor listo -> TCP:5000 | UDP:5001 | HTTP:8080")
HTTPServer(("0.0.0.0", 8080), Web).serve_forever()

