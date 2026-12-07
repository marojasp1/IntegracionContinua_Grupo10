#!/usr/bin/env python3
"""Emula localmente codeship-services.yml + codeship-steps.yml con Docker.

CodeShip (Basic y Pro) llegó al fin de vida el 31/01/2026, así que ya no hay
nube ni la CLI "jet" para ejecutarlos. Este script lee los MISMOS archivos del
repositorio, construye las imágenes de cada servicio, levanta los servicios
de los que dependen y ejecuta cada paso (service + command) en orden, igual
que lo haría CodeShip. No es CodeShip: solo comprueba que los comandos de los
pasos funcionan. Requiere PyYAML:  pip install pyyaml
"""
import shlex
import subprocess
import sys
import time

import yaml

RED = "codeship_local"


def sh(cmd, check=True, **kw):
    print("$", shlex.join(cmd), flush=True)
    return subprocess.run(cmd, check=check, **kw)


def main():
    servicios = yaml.safe_load(open("codeship-services.yml"))
    pasos = yaml.safe_load(open("codeship-steps.yml"))
    sh(["docker", "network", "create", RED], check=False,
       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    levantados, imagenes = [], {}
    try:
        for nombre, s in servicios.items():
            if "build" in s:
                b = s["build"]
                sh(["docker", "build", "-t", b["image"], "-f",
                    f'{b["path"]}/{b["dockerfile"]}', b["path"]])
                imagenes[nombre] = b["image"]
            else:
                imagenes[nombre] = s["image"]
        # Servicios sin build y de los que otros dependen (p. ej. db)
        for nombre, s in servicios.items():
            if "build" not in s:
                cmd = ["docker", "run", "-d", "--rm", "--name", f"cs_{nombre}",
                       "--network", RED, "--network-alias", nombre]
                for k, v in s.get("environment", {}).items():
                    cmd += ["-e", f"{k}={v}"]
                sh(cmd + [s["image"]])
                levantados.append(f"cs_{nombre}")
        time.sleep(10)  # espera simple a que PostgreSQL acepte conexiones
        fallos = 0
        for paso in pasos:
            s = servicios[paso["service"]]
            print(f"\n=== PASO: {paso['name']} (servicio {paso['service']})")
            cmd = ["docker", "run", "--rm", "--network", RED]
            for k, v in s.get("environment", {}).items():
                cmd += ["-e", f"{k}={v}"]
            r = sh(cmd + [imagenes[paso["service"]], "sh", "-c",
                          " ".join(str(paso["command"]).split())], check=False)
            print(f"=== RESULTADO {paso['name']}: "
                  f"{'OK' if r.returncode == 0 else 'FALLO'}")
            fallos += r.returncode != 0
        print("\nTODOS LOS PASOS OK" if not fallos else f"\n{fallos} PASO(S) FALLARON")
        return 1 if fallos else 0
    finally:
        for c in levantados:
            sh(["docker", "stop", c], check=False, stdout=subprocess.DEVNULL)
        sh(["docker", "network", "rm", RED], check=False,
           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    sys.exit(main())
