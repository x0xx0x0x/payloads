import requests
import argparse
import time
import sys

# ==============================================================================
# Clase para colores en terminal
# ==============================================================================
class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

# ==============================================================================
# Función de parseo
# ==============================================================================
def parsear_request_file(path):
    with open(path, "r") as f:
        contenido = f.read()

    partes = contenido.split("\n\n", 1)
    cabecera_raw = partes[0]
    body = partes[1].strip() if len(partes) > 1 else ""

    lineas = cabecera_raw.splitlines()
    primera_linea = lineas[0]
    metodo, path_url, _ = primera_linea.split(" ", 2)

    headers = {}
    host = None
    for linea in lineas[1:]:
        if ":" in linea:
            clave, valor = linea.split(":", 1)
            clave = clave.strip()
            valor = valor.strip()
            headers[clave] = valor
            if clave.lower() == "host":
                host = valor

    if not host:
        print(f"{Colors.RED}[!] No se encontró el header 'Host' en el request file{Colors.RESET}")
        sys.exit(1)

    url = f"{{scheme}}://{host}{path_url}"
    return metodo, url, headers, body


# ==============================================================================
# Carga de Datos y Proxies
# ==============================================================================
def cargar_proxies(path):
    with open(path, "r") as f:
        lineas = [l.strip() for l in f if l.strip()]

    proxies_list = []
    for linea in lineas:
        proxies_list.append({
            "http": f"http://{linea}",
            "https": f"http://{linea}",
            "_raw": linea
        })
    return proxies_list


def cargar_valores(args):
    if args.wordlist:
        with open(args.wordlist, "r") as f:
            return [linea.strip() for linea in f if linea.strip()]
    elif args.rango:
        inicio, fin = map(int, args.rango.split("-"))
        return range(inicio, fin + 1)
    else:
        print(f"{Colors.RED}[!] Debes indicar --wordlist o --rango{Colors.RESET}")
        sys.exit(1)


# ==============================================================================
# Lógica de Peticiones y Control
# ==============================================================================
def hacer_peticion(metodo, url, headers, body, proxy_actual, proxy_raw, valor):
    try:
        respuesta = requests.request(
            metodo,
            url,
            headers=headers,
            data=body.encode(),
            proxies=proxy_actual,
            timeout=8
        )
        return respuesta, None
    except requests.exceptions.RequestException as e:
        return None, e


def detectar_429(metodo, url_template, headers, body_template, valores, delay=0, scheme="https", proxies_list=None):
    url_base = url_template.format(scheme=scheme) if "{scheme}" in url_template else url_template

    usar_proxy = proxies_list is not None
    idx_proxy = 0
    total_proxies = len(proxies_list) if proxies_list else 1

    for valor in valores:
        valor_str = str(valor)
        
        url_fuzzeada = url_base.replace("FUZZ", valor_str)
        body_fuzzeado = body_template.replace("FUZZ", valor_str)
        headers_fuzzeados = {k: v.replace("FUZZ", valor_str) for k, v in headers.items()}

        intentos = 0
        resuelto = False

        while not resuelto and intentos < total_proxies:
            proxy_actual = None
            proxy_raw = None
            if usar_proxy:
                proxy_actual = {
                    "http": proxies_list[idx_proxy]["http"],
                    "https": proxies_list[idx_proxy]["https"],
                }
                proxy_raw = proxies_list[idx_proxy]["_raw"]

            respuesta, error = hacer_peticion(
                metodo, url_fuzzeada, headers_fuzzeados, body_fuzzeado, proxy_actual, proxy_raw, valor
            )
            proxy_info = f" | proxy={proxy_raw}" if proxy_raw else ""

            if error:
                print(f"{Colors.RED}[!] Error con valor={valor}{proxy_info}: {error}{Colors.RESET}")
                if usar_proxy:
                    idx_proxy = (idx_proxy + 1) % total_proxies
                    print(f"    {Colors.YELLOW}[i] Proxy falló, cambiando a: {proxies_list[idx_proxy]['_raw']}{Colors.RESET}")
                intentos += 1
                continue

            if respuesta.status_code == 429:
                retry_after = respuesta.headers.get("Retry-After")
                extra = f" | Retry-After: {retry_after}" if retry_after else ""
                print(f"{Colors.YELLOW}[+] 429 Too Many Requests -> valor={valor}{extra}{proxy_info}{Colors.RESET}")

                if usar_proxy:
                    idx_proxy = (idx_proxy + 1) % total_proxies
                    print(f"    {Colors.YELLOW}[i] Reintentando valor={valor} con proxy: {proxies_list[idx_proxy]['_raw']}{Colors.RESET}")
                intentos += 1
                continue

            print(f"{Colors.WHITE}[-] {respuesta.status_code} -> valor={valor}{proxy_info}{Colors.RESET}")
            resuelto = True

            analizar_respuesta_api(respuesta)

        if not resuelto:
            print(f"    {Colors.RED}[!] valor={valor} recibió 429 en todos los proxies o falló la conexión, se omite{Colors.RESET}")

        if delay:
            time.sleep(delay)


# ==============================================================================
# Análisis de Resultados
# ==============================================================================
def analizar_respuesta_api(respuesta):
    if not respuesta.ok:
        print(f"{Colors.RED}[-] Error en la petición. Código HTTP: {respuesta.status_code}{Colors.RESET}")
        print(f"{Colors.CYAN}{Colors.BOLD}[*] Body devuelto:\n{respuesta.text}{Colors.RESET}") 
        return False

    try:
        json_response = respuesta.json()
        data_obj = json_response.get("data", {})
        
        can_continue = data_obj.get("canContinue")
        masked_email = data_obj.get("maskedEmail")
        masked_phone = data_obj.get("maskedPhone")
        mensaje = json_response.get("message")
        error = json_response.get("error")

        if can_continue is True:
            print(f"{Colors.GREEN}[+] Éxito: canContinue es True.{Colors.RESET}")
            
            # Body destacado en color cian y negrita
            print(f"{Colors.CYAN}{Colors.BOLD}[*] Body completo del servidor:\n{respuesta.text}{Colors.RESET}") 
            
            if mensaje is not None:
                print(f"    {Colors.GREEN}[>] Mensaje recibido: {mensaje}{Colors.RESET}")
            
            if masked_email is not None:
                print(f"    {Colors.GREEN}[>] Email detectado: {masked_email}{Colors.RESET}")
            else:
                print(f"    {Colors.YELLOW}[>] Email: null{Colors.RESET}")
                
            if masked_phone is not None:
                print(f"    {Colors.GREEN}[>] Teléfono detectado: {masked_phone}{Colors.RESET}")
            else:
                print(f"    {Colors.YELLOW}[>] Teléfono: null{Colors.RESET}")

            return True

        elif error is not None:
            print(f"{Colors.RED}[!] El servidor devolvió un error: {error}{Colors.RESET}")
            print(f"{Colors.CYAN}[*] Body completo:\n{respuesta.text}{Colors.RESET}")
            return False
            
        else:
            print(f"{Colors.YELLOW}[-] Respuesta procesada, pero canContinue es False o no existe.{Colors.RESET}")
            print(f"{Colors.CYAN}[*] Body capturado:\n{respuesta.text}{Colors.RESET}")
            return False

    except requests.exceptions.JSONDecodeError:
        print(f"{Colors.RED}[!] Error: La respuesta no es un JSON válido.{Colors.RESET}")
        print(f"{Colors.CYAN}[*] Contenido raw recibido:\n{respuesta.text}{Colors.RESET}")
        return False


# ==============================================================================
# Main
# ==============================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Detector de 429 Too Many Requests con cambio de proxy y reintento automático"
    )
    
    parser.add_argument("requestfile", help="Ruta al archivo de petición raw (ej: request.txt)")
    parser.add_argument("--wordlist", help="Archivo con valores a iterar")
    parser.add_argument("--rango", help="Rango numérico a iterar, ej: 1-100")
    parser.add_argument("--delay", type=float, default=0, help="Espera entre peticiones (segundos)")
    parser.add_argument("--scheme", default="https", choices=["http", "https"], help="Esquema (http/https)")
    parser.add_argument("--proxylist", help="Archivo .txt con proxies (IP:PORT)")

    args = parser.parse_args()

    try:
        metodo, url_template, headers, body_template = parsear_request_file(args.requestfile)
    except Exception as e:
        print(f"{Colors.RED}[!] Error leyendo el archivo de request: {e}{Colors.RESET}")
        sys.exit(1)

    headers_str = str(headers)
    if "FUZZ" not in body_template and "FUZZ" not in url_template and "FUZZ" not in headers_str:
        print(f"{Colors.RED}[!] Error: El placeholder 'FUZZ' debe estar presente en el body, la URL o los headers del request.{Colors.RESET}")
        sys.exit(1)

    valores = cargar_valores(args)

    proxies_list = None
    if args.proxylist:
        try:
            proxies_list = cargar_proxies(args.proxylist)
            print(f"{Colors.GREEN}[i] Se cargaron {len(proxies_list)} proxies.{Colors.RESET}")
        except Exception as e:
            print(f"{Colors.RED}[!] Error cargando proxies: {e}{Colors.RESET}")
            sys.exit(1)

    print(f"{Colors.GREEN}{Colors.BOLD}[*] Iniciando fuzzing en: {url_template}{Colors.RESET}")
    try:
        total_valores = len(valores)
    except TypeError:
        total_valores = "Desconocido (usando generador)"
    print(f"{Colors.GREEN}[*] Total de valores a procesar: {total_valores}{Colors.RESET}")
    
    detectar_429(
        metodo=metodo, 
        url_template=url_template, 
        headers=headers, 
        body_template=body_template, 
        valores=valores, 
        delay=args.delay, 
        scheme=args.scheme, 
        proxies_list=proxies_list
    )
