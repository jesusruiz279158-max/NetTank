import pygame
import socket
import threading
import json
import math

# Pedimos los datos iniciales al usuario
ip_servidor = input("Escribe la IP del servidor (presiona Enter para 127.0.0.1): ")
if ip_servidor == "":
    ip_servidor = "127.0.0.1"

mi_nombre = input("Escribe tu nombre de jugador: ")
if mi_nombre == "":
    mi_nombre = "Jugador1"

# Variables globales para guardar los datos del juego
jugadores = {}
lista_balas = []
numero_secuencia = 0
ultimo_seq_recibido = {}  # Control de orden para paquetes UDP entrantes

# Creamos los sockets TCP y UDP
socket_tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
socket_tcp.settimeout(5.0)  # Tiempo máximo de espera al conectar

try:
    socket_tcp.connect((ip_servidor, 5000))
    socket_tcp.settimeout(None)  # Volver a modo bloqueante para escuchar en segundo plano
except OSError as e:
    print(f"[ERROR DE RED] No se pudo conectar al servidor TCP {ip_servidor}:5000 -> {e}")
    exit()

socket_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
socket_udp.bind(("0.0.0.0", 0))  # Asigna un puerto local válido en Windows antes de usar recvfrom()

# Enviamos mensaje por TCP para unirnos a la partida
try:
    mensaje_unirse = {"t": "JOIN", "n": mi_nombre}
    texto_json = json.dumps(mensaje_unirse) + "\n"
    socket_tcp.sendall(texto_json.encode())

    # Recibimos nuestros datos iniciales desde el servidor
    respuesta = socket_tcp.recv(1024).decode()
    if not respuesta:
        print("[ERROR DE RED] El servidor cerró la conexión o la sala está llena (máx. 4 jugadores).")
        socket_tcp.close()
        exit()

    primera_linea = respuesta.split("\n")[0]
    datos_recibidos = json.loads(primera_linea)
    mis_datos = datos_recibidos["d"]
    jugadores[mi_nombre] = mis_datos
except (OSError, json.JSONDecodeError, KeyError) as e:
    print(f"[ERROR DE PROTOCOLO] Fallo al recibir configuración inicial: {e}")
    socket_tcp.close()
    exit()


# Funcion que escucha mensajes importantes por TCP en segundo plano
def escuchar_tcp():
    while True:
        try:
            datos = socket_tcp.recv(2048).decode()
            if not datos:
                print("[TCP] Conexión cerrada por el servidor.")
                break
            lineas = datos.strip().split("\n")
            for linea in lineas:
                if not linea:
                    continue
                mensaje = json.loads(linea)
                if mensaje["t"] == "SYNC":
                    jugadores_servidor = mensaje["j"]

                    # Borrar jugadores que ya se desconectaron
                    for nombre in list(jugadores.keys()):
                        if nombre not in jugadores_servidor:
                            del jugadores[nombre]
                            ultimo_seq_recibido.pop(nombre, None)

                    # Agregar jugadores nuevos o actualizar puntos
                    for nombre, info in jugadores_servidor.items():
                        if nombre not in jugadores:
                            jugadores[nombre] = info
                        else:
                            jugadores[nombre]["pts"] = info["pts"]

                elif mensaje["t"] == "SHOOT":  
                    # Agregar bala visual disparada por otro jugador: [x, y, vx, vy, dueño]
                    lista_balas.append([mensaje["x"], mensaje["y"], mensaje["vx"], mensaje["vy"], mensaje["de"]])
                    
        except (OSError, json.JSONDecodeError) as e:
            print(f"[TCP] Error en hilo de escucha: {e}")
            break


# Funcion que escucha las posiciones rapidas por UDP en segundo plano
def escuchar_udp():
    while True:
        try:
            paquete, direccion = socket_udp.recvfrom(4096)
            estado = json.loads(paquete.decode())
            for nombre, info in estado.items():
                if nombre != mi_nombre and nombre in jugadores:
                    seq_entrante = info.get("seq", 0)
                    #descartar paquetes atrasados o duplicados para evitar saltos hacia atras
                    if seq_entrante <= ultimo_seq_recibido.get(nombre, -1):
                        continue
                    ultimo_seq_recibido[nombre] = seq_entrante
                    jugadores[nombre]["x"] = info["x"]
                    jugadores[nombre]["y"] = info["y"]
                    jugadores[nombre]["ang"] = info["ang"]
        except OSError:
            break
        except json.JSONDecodeError:
            continue


# Iniciamos los dos hilos para recibir datos sin congelar la ventana
hilo_tcp = threading.Thread(target=escuchar_tcp, daemon=True)
hilo_tcp.start()

hilo_udp = threading.Thread(target=escuchar_udp, daemon=True)
hilo_udp.start()

# Configuracion de la ventana de Pygame
pygame.init()
pantalla = pygame.display.set_mode((700, 500))
pygame.display.set_caption(f"NetTank - {mi_nombre} ({mis_datos["eq"]})")
reloj = pygame.time.Clock()
fuente = pygame.font.SysFont("Arial", 16)

jugando = True
while jugando:
    reloj.tick(30)

    # Revisar eventos del teclado o cerrar ventana
    for evento in pygame.event.get():
        if evento.type == pygame.QUIT:
            jugando = False

        # Disparar cuando se presiona la barra espaciadora
        if evento.type == pygame.KEYDOWN:
            if evento.key == pygame.K_SPACE:
                radianes = math.radians(mis_datos["ang"])
                bala_x = mis_datos["x"] + math.cos(radianes) * 24
                bala_y = mis_datos["y"] + math.sin(radianes) * 24
                vel_x = math.cos(radianes) * 10
                vel_y = math.sin(radianes) * 10
                lista_balas.append([bala_x, bala_y, vel_x, vel_y, mi_nombre])
                try:
                    msg_disparo = {"t": "SHOOT", "de": mi_nombre, "x": bala_x, "y": bala_y, "vx": vel_x, "vy": vel_y}
                    socket_tcp.sendall((json.dumps(msg_disparo) + "\n").encode())
                except OSError:
                    pass

    # Controles de movimiento con las flechas
    teclas = pygame.key.get_pressed()
    if teclas[pygame.K_LEFT]:
        mis_datos["ang"] -=5
    if teclas[pygame.K_RIGHT]:
        mis_datos["ang"] +=5
    if teclas[pygame.K_UP]:
        radianes = math.radians(mis_datos["ang"])
        mis_datos["x"] += math.cos(radianes) * 4
        mis_datos["y"] += math.sin(radianes) * 4
    if teclas[pygame.K_DOWN]:
        radianes = math.radians(mis_datos["ang"])
        mis_datos["x"] -= math.cos(radianes) * 4
        mis_datos["y"] -= math.sin(radianes) * 4

    # Mantener el tanque dentro de los límites de la ventana (700x500)
    mis_datos["x"] = max(20, min(680, mis_datos["x"]))
    mis_datos["y"] = max(20, min(480, mis_datos["y"]))

    # Mandar nuestra posicion actual por UDP al servidor
    numero_secuencia += 1
    paquete_posicion = {
        "n": mi_nombre,
        "seq": numero_secuencia,
        "x": mis_datos["x"],
        "y": mis_datos["y"],
        "ang": mis_datos["ang"]
    }
    try:
        datos_udp = json.dumps(paquete_posicion).encode()
        socket_udp.sendto(datos_udp, (ip_servidor, 5001))
    except OSError:
        pass

    # Mover balas y revisar si golpearon a un enemigo
    for bala in lista_balas[:]:
        bala[0] = bala[0] + bala[2]
        bala[1] = bala[1] + bala[3]

        # Si la bala sale de la pantalla, la borramos
        if bala[0] < 0 or bala[0] > 700 or bala[1] < 0 or bala[1] > 500:
            lista_balas.remove(bala)
            continue

        # Revisar choque contra tanques del otro equipo (visual para todos, HIT por TCP solo el dueño)
        for nombre, datos in list(jugadores.items()):
            # Identificar quién disparó esta bala y su equipo
            dueno_bala = bala[4]
            if dueno_bala in jugadores and nombre != dueno_bala and datos["eq"] != jugadores[dueno_bala]["eq"]:
                distancia = math.hypot(bala[0] - datos["x"], bala[1] - datos["y"])
                if distancia < 22:  # Radio del tanque (18) + radio de la bala (5)
                    # Solo el dueño de la bala notifica el impacto por TCP al servidor
                    if dueno_bala == mi_nombre:
                        try:
                            mensaje_golpe = {"t": "HIT", "de": mi_nombre, "a": nombre}
                            socket_tcp.sendall((json.dumps(mensaje_golpe) + "\n").encode())
                        except OSError as e:
                            print(f"[TCP] No se pudo enviar el impacto: {e}")
                    
                    # Todos los clientes eliminan la bala de su pantalla al impactar
                    if bala in lista_balas:
                        lista_balas.remove(bala)
                    break

    # Dibujar fondo, tanques, marcador y balas
    pantalla.fill((30, 30, 35))

    linea_texto = 0
    for nombre, datos in list(jugadores.items()):
        color = (60, 140, 255) if datos["eq"] == "AZUL" else (235, 70, 70)

        pos_x = int(datos["x"])
        pos_y = int(datos["y"])
        radianes = math.radians(datos["ang"])

        # Dibujar cuerpo del tanque y su canon
        pygame.draw.circle(pantalla, color, (pos_x, pos_y), 18)
        fin_canon_x = pos_x + math.cos(radianes) * 25
        fin_canon_y = pos_y + math.sin(radianes) * 25
        pygame.draw.line(pantalla, (255, 255, 255), (pos_x, pos_y), (fin_canon_x, fin_canon_y), 4)

        # Dibujar texto del marcador arriba a la izquierda
        texto_marcador = f"[{datos['eq']}] {nombre}: {datos['pts']}"
        imagen_texto = fuente.render(texto_marcador, True, color)
        pantalla.blit(imagen_texto, (10, 10 + linea_texto * 20))
        linea_texto += 1

    # Dibujar todas las balas
    for bala in lista_balas:
        pygame.draw.circle(pantalla, (255, 220, 50), (int(bala[0]), int(bala[1])), 5)
    info_red = f"Servidor: {ip_servidor} | TCP:5000 UDP:5001 | Paquetes UDP env: {numero_secuencia}"
    texto_red = fuente.render(info_red, True, (180, 180, 180))
    pantalla.blit(texto_red, (10, 475))    
    pygame.display.flip()

# Cierre ordenado de recursos
pygame.quit()
socket_tcp.close()
socket_udp.close()