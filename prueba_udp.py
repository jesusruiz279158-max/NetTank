import socket
import json
import time

IP_SERVIDOR = "127.0.0.1"
NOMBRE_PRUEBA = "Bot_Prueba_UDP"

# 1. Registrar el jugador por TCP para que el servidor acepte sus paquetes UDP
tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
tcp.connect((IP_SERVIDOR, 5000))
tcp.sendall((json.dumps({"t": "JOIN", "n": NOMBRE_PRUEBA}) + "\n").encode())
tcp.recv(1024)  # Esperar confirmación "OK"
time.sleep(0.5)

# 2. Enviar secuencia UDP alterada (normal -> pérdida -> desordenado)
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
secuencias = [1, 2, 5, 3, 4, 6]  # Salta del 2 al 5 (pérdida) y luego manda 3 y 4 (desordenados)

for seq in secuencias:
    paquete = {
        "n": NOMBRE_PRUEBA,
        "seq": seq,
        "x": 100 + seq * 5,
        "y": 100,
        "ang": 0
    }
    udp.sendto(json.dumps(paquete).encode(), (IP_SERVIDOR, 5001))
    print(f"[CLIENTE PRUEBA] Enviado datagrama UDP con seq={seq}")
    time.sleep(0.3)

# 3. Cerrar conexiones de prueba
time.sleep(0.5)
udp.close()
tcp.close()
print("[CLIENTE PRUEBA] Prueba finalizada.")