# Idea — Edición manual de sílabas

Estado: **sin implementar**. Anotada el 2026-11-07 como posible siguiente paso.

## Contexto

Cada palabra con varias sílabas guarda un inicio y un fin por sílaba
(`WordTiming.syllables`). En el `.ass` cada sílaba es un `\kf`. Hoy esas
sílabas no se pueden editar a mano. Salen del Auto-Sync y después se
reajustan solas cuando se mueve la palabra:

- Si la palabra tiene una nota sostenida, esa sílaba absorbe el cambio de
  duración y las demás mantienen su ritmo.
- Una sílaba de menos de 0.06 s se considera un error del alineador y pasa
  a durar 0.15 s. Ese tiempo se le quita a la sílaba más larga.

Cuando las sílabas de una palabra salen mal, en el detalle de palabras hay
dos opciones (clic derecho sobre la palabra):

- **Re-sincronizar sílabas de esta palabra.** El Auto-Sync se ejecuta solo
  dentro del inicio y el fin de la palabra.
- **Repartir sílabas por igual.**

## Idea

Arrastrar a mano los bordes de cada sílaba en el detalle de palabras, igual
que hoy se arrastran los bordes de las palabras.

Sirve para los casos que las dos opciones anteriores no resuelven: palabras
que el modelo no oye (gritos, distorsión, coros encima), donde re-sincronizar
vuelve a fallar y el reparto por igual no coincide con lo que se canta.

## Por qué no ahora

- Es bastante trabajo de interfaz: otra fila o nivel de zoom en la línea de
  tiempo de palabras, arrastre de bordes y deshacer por sílaba.
- Primero vale la pena ver si re-sincronizar la palabra y repartir por igual
  alcanzan en la práctica.

## Alternativa más barata (descartada por ahora)

**"Alargar la última sílaba"**: todas las sílabas a ritmo normal (~0.15 s) y
la última se queda con el resto. Es el patrón de una nota sostenida
(`u-ta-e~~~`). Se descartó por parecer innecesaria con las otras dos
opciones disponibles.
