# Rifa de regalos

Página para la rifa de fin de año. **Todos los empleados reciben un regalo.** Cada uno entra con su nombre completo y tiene una sola oportunidad: raspa un boleto de 6 casillas hasta encontrar 3 iguales (esa es la categoría de su regalo), luego gira un carrusel y descubre cuál le tocó. Al final ve un comprobante con folio.

Django 5.1 + Postgres 16 + Gunicorn, todo en Docker.

## 1. Arrancar

```powershell
copy .env.example .env      # en Linux/Mac: cp .env.example .env
# Edita .env: contraseñas, DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, fechas de la rifa
docker compose up -d --build
```

- Página de la rifa: http://localhost:8000/
- Panel (resultados y sorteo final): http://localhost:8000/panel/
- Administración: http://localhost:8000/admin/

El usuario administrador se crea solo al arrancar con `DJANGO_SUPERUSER_USERNAME` y `DJANGO_SUPERUSER_PASSWORD`.

## 2. Probar con datos de ejemplo

```powershell
docker compose exec web python manage.py cargar_demo
```

Crea 13 empleados y 13 regalos. Prueba con `Carlos Ruiz`, `maria garcia`, `Jorge Peres Luna` (con error de dedo, te pregunta "¿Eres tú?") o `Ana López` (hay dos y te deja elegir).

Para borrar la demo antes de cargar los datos reales:

```powershell
docker compose exec web python manage.py cargar_demo --forzar   # borra todo y vuelve a cargar la demo
docker compose exec web python manage.py flush                   # borra TODO (incluido el admin; reinicia el contenedor para recrearlo)
```

## 3. Cargar empleados y regalos

### Desde el panel (lo más fácil)

Entra a **/panel/** y en "Cargar datos" sube tus archivos. Ahí mismo puedes descargar las plantillas. Llénalas en Excel y guárdalas como CSV (sirve "CSV UTF-8" o "CSV delimitado por comas"; también acepta punto y coma).

**Empleados**:

| nombre | numero_empleado |
|---|---|
| Ana López Ruiz | 1001 |

- `nombre` es el **nombre completo**, como lo van a escribir los empleados (al menos nombre y un apellido). `numero_empleado` es opcional.
- Al entrar no importan acentos, mayúsculas ni espacios de más. Basta con nombre y un apellido si no hay otra persona que coincida ("Ana López" encuentra a "Ana López Ruiz").
- Si varias personas coinciden, la página muestra los nombres para que cada quien elija el suyo. Si hay dos personas con **exactamente** el mismo nombre, se distinguen por el número de empleado, así que cárgalo para ellas.
- Si alguien escribe con error de dedo ("Jorge Peres"), la página le pregunta "¿Eres tú?" con los nombres más parecidos.
- Si el nombre ya existe, la fila se ignora. Marca "Actualizar el nombre y el número" para corregirlo.
- La columna `fecha_nacimiento` (dd-mm) ya no se usa para entrar; es opcional.

**Regalos**:

| nombre | categoria | cantidad | premium | icono | categoria_icono |
|---|---|---|---|---|---|
| Pantalla 50'' | Tecnología | 2 | si | 📺 | 🤖 |
| Cafetera | Hogar | 4 | | hot-beverage | house |

- `cantidad`: cuántas unidades hay de ese regalo.
- `premium`: `si` para que salga en dorado en la tómbola (el efecto de "casi le toca").
- `icono` y `categoria_icono`: íconos a color (Fluent Emoji de Microsoft). Escribe el emoji (`📺`) o su nombre (`television`). En **/panel/iconos/** está el catálogo completo de 158, con buscador; da clic en uno para copiar su nombre. Son opcionales: si no pones nada, sale 🎁. Si escribes uno que no existe, se usa 🎁 y el panel te avisa en qué línea. Los íconos de línea de [Tabler](https://tabler.io/icons) (`ti-…`) también funcionan.
- **Cada vez que subes un archivo de regalos, se agregan**: si lo subes dos veces, quedan duplicados. Para quitar regalos usa /admin/ → Premios.
- Conviene tener 3 o más regalos distintos por categoría y al menos uno premium en cada una.
- Usa al menos 3 categorías: en el raspadito, las categorías que no le tocaron aparecen como distractores. Con menos de 3, se completan con íconos genéricos (estrella, campana, copo).

Abajo de los formularios ves el inventario y si alcanzan los regalos para todos.

### Uno por uno

En **/admin/** → Empleados o Premios → "Agregar". También sirve para editar o borrar.

### Desde la terminal

Pon los CSV en la carpeta `datos/` y ejecuta:

```powershell
docker compose exec web python manage.py cargar_empleados datos/empleados.csv
docker compose exec web python manage.py cargar_premios datos/premios.csv
docker compose exec web python manage.py verificar_premios
```

### Reiniciar después de las pruebas

En /panel/ → "Reiniciar la rifa" (escribe REINICIAR para confirmar), o:

```powershell
docker compose exec web python manage.py reiniciar_rifa
```

Libera todos los regalos asignados. Empleados y regalos se conservan.

## 4. Configuración (.env)

| Variable | Para qué |
|---|---|
| `RIFA_INICIO` / `RIFA_FIN` | Ventana de participación en hora de CDMX, p. ej. `2026-12-18T09:00`. Antes de abrir se muestra una cuenta regresiva. |
| `RIFA_REQUIERE_NUM_EMPLEADO` | `1` para pedir también el número de empleado. **Muy recomendado**: con solo el nombre, cualquiera puede entrar por un compañero. Con esto activado, todos deben tener su número cargado. |
| `RIFA_MAX_INTENTOS_FALLIDOS` / `RIFA_VENTANA_MINUTOS` | Bloqueo por IP tras varios nombres no encontrados (8 en 15 min por defecto). |
| `RIFA_EMPRESA` / `RIFA_TITULO` | Encabezado de la página. |

Después de cambiar `.env`: `docker compose up -d`.

**Ojo con el bloqueo por IP:** si todos entran desde la red de la oficina, comparten IP pública y 8 errores de cualquier persona bloquean a todos por 15 min. En ese caso sube `RIFA_MAX_INTENTOS_FALLIDOS` (p. ej. 50) o activa el número de empleado.

## 5. Cómo se evitan los duplicados

Toda la asignación ocurre en el servidor (`rifa/services.py → participar`), dentro de una transacción de Postgres:

1. Se bloquea la fila del empleado (`SELECT … FOR UPDATE`): un doble clic o dos pestañas esperan y reciben el mismo resultado.
2. Se toma un premio libre al azar con `FOR UPDATE SKIP LOCKED`: dos personas al mismo tiempo nunca obtienen el mismo.
3. `Premio.empleado` es `OneToOne`: aunque cambie el código, la base de datos rechaza un segundo premio para el mismo empleado.

El navegador solo recibe el resultado y hace la animación. Si alguien recarga la página o vuelve a entrar, ve su mismo premio.

Pruebas (incluye 60 personas entrando al mismo tiempo con doble clic):

```powershell
docker compose exec web python manage.py test rifa
```

## 6. Durante y después de la rifa

- **/panel/**: quién ya participó, qué le tocó, cuántos regalos quedan y exportación a CSV (se abre bien en Excel).
- **Entregar regalos (en /panel/ → Entregas)**: el empleado muestra su comprobante, escribes el folio (basta con los últimos caracteres), su nombre o su número de empleado y presionas **Entregar**. Queda guardada la hora. Si te equivocas de fila, usa **Deshacer**. El filtro "Por entregar" muestra lo que falta.
- **/admin/ → Premios**: también tiene la acción "Marcar como entregado", para marcar varios a la vez.
- **/admin/ → Empleados**: acción "Anular participación" si alguien entró con el nombre de otra persona. Libera el premio y el empleado puede volver a participar.

## 7. Publicarla para los empleados

- Pon el dominio o IP en `DJANGO_ALLOWED_HOSTS` y la URL completa en `DJANGO_CSRF_TRUSTED_ORIGINS`.
- Para HTTPS, pon un proxy delante (Caddy, nginx o Cloudflare Tunnel) y usa `DJANGO_HTTPS=1` y `RIFA_CONFIAR_X_FORWARDED_FOR=1`.
- Respaldo de la base: `docker compose exec db pg_dump -U rifa rifa > respaldo.sql`
