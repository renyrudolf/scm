# Email para cliente: integracion con WMS API

Asunto: Guia paso a paso para empezar a usar la API de WMS

Hola,

Te dejo una guia muy practica para empezar a integrar vuestro ERP con la API de WMS. La idea es ir paso a paso, sin dar nada por supuesto, y que puedas comprobar por ti mismo que cada parte funciona antes de pasar a la siguiente.

No necesitas conocer ningun lenguaje concreto para seguir esta explicacion. Vamos a tratar la API como una puerta de entrada al sistema WMS: le enviamos una peticion, la API hace algo, y nos responde con un resultado.

## 1. Que es una API en este caso

Una API es una forma ordenada de hablar con otro sistema.

En vez de que una persona entre manualmente en una pantalla para crear articulos o consultar stock, vuestro ERP puede enviar mensajes a la API.

Cada mensaje tiene:

- una direccion, por ejemplo `/stock`;
- una accion, por ejemplo consultar o crear;
- unos datos, si hacen falta;
- una respuesta de la API.

Los datos se envian en formato JSON. JSON es texto con esta pinta:

```json
{
  "sku": "SKU-001",
  "name": "Caja de tornillos M6"
}
```

Piensalo como una ficha con campos y valores.

## 2. Donde esta la API

La direccion base de la API es:

```text
https://forklift-fhhqfpd2edhyf7g8.westeurope-01.azurewebsites.net
```

La documentacion interactiva esta aqui:

```text
https://forklift-fhhqfpd2edhyf7g8.westeurope-01.azurewebsites.net/docs
```

Y una documentacion alternativa, mas de lectura, aqui:

```text
https://forklift-fhhqfpd2edhyf7g8.westeurope-01.azurewebsites.net/redoc
```

Mi recomendacion: empieza por `/docs`. Esa pagina permite probar la API desde el navegador, sin programar nada.

## 3. Como probar desde `/docs`

Abre:

```text
https://forklift-fhhqfpd2edhyf7g8.westeurope-01.azurewebsites.net/docs
```

Veras una lista de operaciones. Cada una tiene un boton o bloque con su nombre, por ejemplo:

- `POST /auth/token`
- `GET /stock`
- `POST /items`
- `POST /documents`

Para probar una operacion:

1. Abre el bloque de la operacion.
2. Pulsa `Try it out`.
3. Rellena los datos de ejemplo.
4. Pulsa `Execute`.
5. Mira el codigo de respuesta y el cuerpo de respuesta.

Si el codigo es `200` o `201`, normalmente significa que ha ido bien.

Si el codigo es `401`, suele significar que falta identificarse o que el token no es valido.

Si el codigo es `422`, normalmente falta algun campo o algun dato tiene un formato incorrecto.

## 4. Primer paso: comprobar que el servicio responde

Antes de crear nada, prueba si el servicio esta vivo.

Endpoint:

```http
GET /health
```

En `/docs`, busca `GET /health`, abrelo y pulsa `Execute`.

Si responde correctamente, ya sabemos que la API esta disponible.

## 5. Segundo paso: iniciar sesion

La mayoria de operaciones necesitan que te identifiques. Para eso se pide un token.

Un token es como una acreditacion temporal. No es tu contrasena. Es una cadena larga de texto que se envia en las siguientes peticiones para demostrar que ya has iniciado sesion.

Endpoint:

```http
POST /auth/token
```

Credenciales de prueba:

```text
admin / admin123
user / user123
```

En `/docs`, abre `POST /auth/token`, pulsa `Try it out` y pon:

```json
{
  "username": "admin",
  "password": "admin123"
}
```

Pulsa `Execute`.

La respuesta deberia parecerse a esto:

```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 900
}
```

Que significa cada campo:

- `access_token`: token que usaras para llamar a la API.
- `refresh_token`: token para renovar la sesion cuando el primero caduque.
- `token_type`: normalmente sera `bearer`.
- `expires_in`: cuanto dura el access token, en segundos.

Para probar en `/docs`, copia el `access_token`.

Arriba en Swagger hay un boton `Authorize`. Pulsa ese boton y pega:

```text
Bearer <access_token>
```

Sustituye `<access_token>` por el token real.

Ejemplo:

```text
Bearer eyJhbGciOi...
```

A partir de ese momento, `/docs` enviara el token automaticamente en las operaciones protegidas.

## 6. Comprobar quien soy

Antes de tocar datos reales, conviene confirmar que la sesion funciona.

Endpoint:

```http
GET /auth/me
```

En `/docs`, ejecuta `GET /auth/me`.

Si el token esta bien, la API respondera con el usuario y su rol.

Si responde `401`, vuelve al paso de login y revisa que hayas pegado el token con la palabra `Bearer` delante.

## 7. Crear un articulo

Ahora vamos a crear un articulo en el catalogo.

Endpoint:

```http
POST /items
```

Importante: esta operacion requiere usuario administrador. Usa `admin / admin123`.

Ejemplo de datos:

```json
{
  "sku": "SKU-001",
  "name": "Caja de tornillos M6",
  "description": "Caja de 100 tornillos de acero inoxidable M6 x 20mm.",
  "unit": "box",
  "initial_stock": 50
}
```

Explicacion de los campos:

- `sku`: codigo unico del articulo.
- `name`: nombre visible del articulo.
- `description`: descripcion mas larga.
- `unit`: unidad de medida, por ejemplo `box`, `unit`, `kg`.
- `initial_stock`: cantidad inicial disponible.

Si todo va bien, la API respondera con codigo `201`. Ese codigo significa "creado correctamente".

La respuesta incluira un `id`. Guarda ese `id`, porque puede hacer falta para crear documentos de movimiento.

Errores normales:

- `401`: no has enviado token o el token no sirve.
- `403`: el usuario no tiene permiso de administrador.
- `409`: ya existe un articulo con el mismo `sku`.
- `422`: falta algun campo o un valor no cumple el formato esperado.

## 8. Consultar stock

Despues de crear articulos, puedes consultar el stock.

Endpoint:

```http
GET /stock
```

Este endpoint acepta parametros de paginacion:

```text
page=1
page_size=20
```

En lenguaje simple:

- `page`: que pagina quieres ver.
- `page_size`: cuantos resultados quieres por pagina.

Ejemplo:

```http
GET /stock?page=1&page_size=20
```

La respuesta tendra una forma parecida a esta:

```json
{
  "items": [
    {
      "item_id": "itm_f3040c705670",
      "sku": "SKU-001",
      "name": "Caja de tornillos M6",
      "unit": "box",
      "quantity": 50,
      "snapshot_at": "2026-05-28T05:33:22.635Z"
    }
  ],
  "page": 1,
  "page_size": 20,
  "total_items": 42,
  "total_pages": 3
}
```

Lo importante:

- `quantity` es la cantidad disponible.
- `snapshot_at` es el momento en que se tomo la foto del stock.
- `total_pages` te dice si hay mas paginas que consultar.

## 9. Crear un documento de movimiento

Los documentos cambian el stock.

Endpoint:

```http
POST /documents
```

Un documento tiene dos partes:

- `header`: la cabecera, con datos generales.
- `lines`: las lineas, con los articulos y cantidades.

Tipos de documento:

- `INBOUND`: entrada de mercancia. Suma stock.
- `OUTBOUND`: salida de mercancia. Resta stock.
- `ADJUSTMENT`: ajuste de inventario. Suma stock segun la cantidad indicada.

Ejemplo de entrada:

```json
{
  "header": {
    "warehouse_id": "WH-01",
    "document_type": "INBOUND",
    "document_number": "ALB-2026-0001",
    "party": {
      "code": "PROV-001",
      "name": "Suministros Industriales S.L.",
      "tax_id": "B12345678"
    },
    "document_date": "2026-05-28T05:33:22Z",
    "urgent": false,
    "observations": "Entrega en muelle 3 antes de las 12:00."
  },
  "lines": [
    {
      "material_id": "itm_f3040c705670",
      "quantity": 10,
      "line_number": 1,
      "observations": "Entrada inicial"
    }
  ]
}
```

Campos importantes:

- `warehouse_id`: almacen donde ocurre el movimiento.
- `document_type`: tipo de movimiento.
- `document_number`: numero del documento. Si no se manda, la API puede generarlo.
- `party`: tercero relacionado, por ejemplo proveedor o cliente.
- `material_id`: id del articulo que se mueve.
- `quantity`: cantidad a mover.

La API aplica el documento de forma atomica. Esto significa que se aplica todo o no se aplica nada.

Ejemplo: si un documento tiene tres lineas y una falla porque no hay stock suficiente, la API no aplica ninguna linea. Esto evita dejar el stock a medias.

Errores normales:

- `404`: alguna linea usa un articulo que no existe.
- `409`: no hay stock suficiente para aplicar una salida.
- `422`: el documento no tiene el formato esperado.

## 10. Como validar que todo funciona

Te recomiendo este orden:

1. Probar `GET /health`.
2. Hacer login con `POST /auth/token`.
3. Pegar el token en `Authorize`.
4. Probar `GET /auth/me`.
5. Crear un articulo con `POST /items`.
6. Consultar `GET /stock` y comprobar que aparece.
7. Crear un documento `INBOUND` para sumar stock.
8. Volver a consultar `GET /stock`.
9. Crear un documento `OUTBOUND` pequeno para restar stock.
10. Volver a consultar `GET /stock`.
11. Probar una salida demasiado grande para ver el error `409`.

Con esos pasos habras validado el ciclo completo:

```text
login -> crear articulo -> consultar stock -> mover stock -> validar resultado
```

## 11. Como se veria desde una integracion real

Cuando lo conecteis al ERP, el ERP tendra que hacer lo mismo que hemos probado manualmente:

1. Pedir token.
2. Guardar temporalmente el token.
3. Enviar el token en cada llamada protegida.
4. Crear articulos cuando sea necesario.
5. Consultar stock cuando necesite sincronizar existencias.
6. Crear documentos cuando haya entradas, salidas o ajustes.
7. Manejar errores de forma clara.

Por ejemplo, si la API devuelve `409` por stock insuficiente, el ERP no deberia seguir como si todo hubiera ido bien. Deberia registrar el error y mostrarlo a la persona responsable.

## 12. Reglas practicas para evitar problemas

- No guardes la contrasena en logs.
- No pegues tokens en correos o chats.
- Guarda el `access_token` solo el tiempo necesario.
- Si recibes `401`, renueva el token o vuelve a iniciar sesion.
- Si recibes `422`, revisa el JSON enviado.
- Si recibes `409`, revisa si hay duplicados o stock insuficiente.
- Prueba primero con pocos datos antes de automatizar volumen.

## 13. Resumen corto

Para avanzar con seguridad:

1. Abre `/docs`.
2. Prueba `/health`.
3. Haz login.
4. Autoriza Swagger con `Bearer <access_token>`.
5. Crea un item.
6. Consulta stock.
7. Crea un documento.
8. Comprueba que el stock cambia.

Cuando estos pasos funcionen manualmente, ya podemos pasar a la integracion desde el ERP con mucha mas confianza.

Un saludo.
