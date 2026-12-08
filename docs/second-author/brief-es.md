# Preguntas para evaluar el asistente: instrucciones para el segundo autor

Gracias por ayudar. Este proyecto simula cómo un comité de crédito repartiría una cartera comercial hipotética entre tres segmentos de empresas (corporativo, empresarial y pymes) con datos públicos de la Superintendencia Financiera. Un asistente recibe una pregunta en español, la convierte en un escenario y explica el resultado de un optimizador. Queremos medir si un modelo de lenguaje entiende preguntas escritas por alguien distinto de quien escribió las preguntas de prueba actuales.

**Antes de empezar, por favor no lea** `docs/assistant-questions-2026-12-07.json`, la lección 11 (`docs/learning/11-spanish-assistant.md`) ni `scripts/interpret.py`. Si conoce la redacción de las preguntas existentes, las suyas dejarían de ser independientes.

## Qué escribir

Al menos **diez preguntas**, como las haría un miembro de un comité de riesgo, con su propia redacción. Mezcle:

- **Preguntas que el asistente debería responder** (al menos seis).
- **Preguntas que debería rechazar o en las que debería pedir una aclaración** (al menos tres): un banco o una fecha sin cálculos, una opción que no existe, una pregunta ambigua o fuera de tema.
- **Al menos una pregunta de seguimiento**, que dependa de la anterior (por ejemplo «¿y con un límite más estricto?»).

Para cada pregunta, escriba también **qué espera que entienda el asistente**, en sus palabras: la fecha, qué quiere saber y cualquier opción que haya pedido. Si cree que debe rechazarla o pedir aclaración, diga por qué. No hace falta usar los nombres técnicos de abajo; los traduciremos con usted y usted confirmará cada escenario antes de que algún modelo vea las preguntas.

## Qué puede responder el asistente

- **Fechas.** Decisiones al cierre de cada mes, del 31 de octubre de 2022 al 30 de septiembre de 2026. La mora observada tres meses después solo existe para decisiones hasta el 30 de junio de 2026.
- **Qué preguntar.** (1) Qué asignación sugiere cada modelo, con su margen y si el límite de mora está activo. (2) Qué pasó después: la mora observada y si se superó el límite. (3) Por qué cambió una asignación al excluir los sobregiros y las tarjetas de crédito empresariales del cálculo de las tasas.
- **A quién.** El sistema bancario en conjunto o Bancolombia. Ningún otro banco.
- **Límite de mora.** El percentil 50, 75 (por defecto) o 90 de la mora histórica, o un valor fijo entre 3,82 % y 5,51 %.
- **Modelos de pronóstico.** Carry-forward (repetir el último dato), ridge, boosting, gross only, el selector, y los colchones: carry-forward más un colchón de la mediana o de los percentiles 75 o 90 de sus errores pasados, calculado con toda la historia o solo con la reciente.
- **Otras opciones** (solo para el sistema): tasas con o sin sobregiros y tarjetas empresariales; asignar las tasas por tamaño de empresa o por tipo de crédito; costo de fondeo promedio (CUIF) o marginal (CDT); pérdida esperada de la cartera vigente, ajustada por la mora o con toda la provisión.

Si una pregunta pide algo que no está en esta lista, el asistente debe rechazarla, no inventar una respuesta. Esas preguntas son útiles.

## Cómo entregarlas

Llene `questions-template.json` en esta carpeta (o envíe el texto y lo pasamos nosotros). Ponga su nombre o iniciales y la fecha. Las preguntas y sus escenarios se fijan en un commit antes de cualquier ejecución del modelo, y no se modifican después.
