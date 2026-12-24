# Plan de la campaña de QPU (B5)

Generado por `scripts/10_campana_qpu.py --plan` (sin conexión; determinista). Tiempos estimados
con el estimador offline de dwave-cloud-client y las propiedades guardadas de Advantage2_system1. Cada llamada = 1 lote de 100 lecturas con su propio spin-reversal (gauge).
chain strength en unidades Ising del problema lógico, antes del escalado al hardware; `factor` = divisor al hardware (unidades lógicas por unidad de hardware).

## 0. Prueba de humo (aprobación separada)

Hash: `6567f93108c996d0` · tope 0.5 s · 1 llamada

| instancia | λ | valor λ | chain strength | valor | anneal (µs) | lecturas | qubits | cadena máx. | factor | QPU est. (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| madrid_n6_k3 | critical | 117.62 | utc | 146.61 | 20 | 100 | 32 | 3 | 146.6 | 0.0485 |

## 1. Campaña C1

Hash: `70b95e2f8d77b0b9` · 280 llamadas · **14.14 s de QPU estimados** · tope duro 60 s (acumulando `qpu_access_time` real)

| # | configuración | instancia | λ | valor λ | chain strength | valor | anneal (µs) | lecturas | lotes | qubits | cadena máx. | factor | QPU est. (s) | llamadas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | n6-current-utc-a20 | madrid_n6_k3 | current | 992.87 | utc | 996.57 | 20 | 1000 | 10 | 32 | 3 | 996.6 | 0.485 | 1–10 |
| 2 | n6-current-maxj-a20 | madrid_n6_k3 | current | 992.87 | maxj | 496.43 | 20 | 1000 | 10 | 32 | 3 | 496.4 | 0.485 | 11–20 |
| 3 | n6-maxmin-utc-a20 | madrid_n6_k3 | maxmin | 559.63 | utc | 566.36 | 20 | 1000 | 10 | 32 | 3 | 566.4 | 0.485 | 21–30 |
| 4 | n6-maxmin-maxj-a20 | madrid_n6_k3 | maxmin | 559.63 | maxj | 279.82 | 20 | 1000 | 10 | 32 | 3 | 279.8 | 0.485 | 31–40 |
| 5 | n6-critical-utc-a20 | madrid_n6_k3 | critical | 117.62 | utc | 146.61 | 20 | 1000 | 10 | 32 | 3 | 146.6 | 0.485 | 41–50 |
| 6 | n6-critical-maxj-a20 | madrid_n6_k3 | critical | 117.62 | maxj | 58.81 | 20 | 1000 | 10 | 32 | 3 | 58.8 | 0.485 | 51–60 |
| 7 | n10-current-utc-a20 | madrid_n10_k3 | current | 1303.81 | utc | 1306.15 | 20 | 1000 | 10 | 57 | 3 | 1306.1 | 0.492 | 61–70 |
| 8 | n10-current-maxj-a20 | madrid_n10_k3 | current | 1303.81 | maxj | 651.90 | 20 | 1000 | 10 | 57 | 3 | 651.9 | 0.492 | 71–80 |
| 9 | n10-maxmin-utc-a20 | madrid_n10_k3 | maxmin | 581.22 | utc | 586.80 | 20 | 1000 | 10 | 57 | 3 | 586.8 | 0.492 | 81–90 |
| 10 | n10-maxmin-maxj-a20 | madrid_n10_k3 | maxmin | 581.22 | maxj | 290.61 | 20 | 1000 | 10 | 57 | 3 | 290.6 | 0.492 | 91–100 |
| 11 | n10-critical-utc-a20 | madrid_n10_k3 | critical | 150.17 | utc | 170.77 | 20 | 1000 | 10 | 57 | 3 | 170.8 | 0.492 | 101–110 |
| 12 | n10-critical-maxj-a20 | madrid_n10_k3 | critical | 150.17 | maxj | 75.08 | 20 | 1000 | 10 | 57 | 3 | 75.1 | 0.492 | 111–120 |
| 13 | n20-current-utc-a20 | madrid_n20_k3 | current | 1344.96 | utc | 1347.27 | 20 | 1000 | 10 | 128 | 4 | 1347.3 | 0.505 | 121–130 |
| 14 | n20-current-maxj-a20 | madrid_n20_k3 | current | 1344.96 | maxj | 672.48 | 20 | 1000 | 10 | 128 | 4 | 672.5 | 0.505 | 131–140 |
| 15 | n20-maxmin-utc-a20 | madrid_n20_k3 | maxmin | 581.22 | utc | 586.94 | 20 | 1000 | 10 | 128 | 4 | 586.9 | 0.505 | 141–150 |
| 16 | n20-maxmin-maxj-a20 | madrid_n20_k3 | maxmin | 581.22 | maxj | 290.61 | 20 | 1000 | 10 | 128 | 4 | 290.6 | 0.505 | 151–160 |
| 17 | n20-critical-utc-a20 | madrid_n20_k3 | critical | 169.04 | utc | 188.02 | 20 | 1000 | 10 | 128 | 4 | 188.0 | 0.505 | 161–170 |
| 18 | n20-critical-maxj-a20 | madrid_n20_k3 | critical | 169.04 | maxj | 84.52 | 20 | 1000 | 10 | 128 | 4 | 84.5 | 0.505 | 171–180 |
| 19 | n50-current-utc-a20 | madrid_n50_k3 | current | 1423.20 | utc | 1424.91 | 20 | 1000 | 10 | 545 | 7 | 1424.9 | 0.525 | 181–190 |
| 20 | n50-current-maxj-a20 | madrid_n50_k3 | current | 1423.20 | maxj | 711.60 | 20 | 1000 | 10 | 545 | 7 | 711.6 | 0.525 | 191–200 |
| 21 | n50-maxmin-utc-a20 | madrid_n50_k3 | maxmin | 1001.11 | utc | 1003.70 | 20 | 1000 | 10 | 545 | 7 | 1003.7 | 0.525 | 201–210 |
| 22 | n50-maxmin-maxj-a20 | madrid_n50_k3 | maxmin | 1001.11 | maxj | 500.56 | 20 | 1000 | 10 | 545 | 7 | 500.6 | 0.525 | 211–220 |
| 23 | n50-critical-utc-a20 | madrid_n50_k3 | critical | 201.18 | utc | 214.37 | 20 | 1000 | 10 | 545 | 7 | 214.4 | 0.525 | 221–230 |
| 24 | n50-critical-maxj-a20 | madrid_n50_k3 | critical | 201.18 | maxj | 100.59 | 20 | 1000 | 10 | 545 | 7 | 100.6 | 0.525 | 231–240 |
| 25 | n100-current-utc-a20 | madrid_n100_k3 | current | 1508.86 | utc | 1510.42 | 20 | 1000 | 10 | 1928 | 17 | 1510.4 | 0.525 | 241–250 |
| 26 | n100-current-maxj-a20 | madrid_n100_k3 | current | 1508.86 | maxj | 754.43 | 20 | 1000 | 10 | 1928 | 17 | 754.4 | 0.525 | 251–260 |
| 27 | n100-maxmin-utc-a20 | madrid_n100_k3 | maxmin | 1004.21 | utc | 1006.74 | 20 | 1000 | 10 | 1928 | 17 | 1006.7 | 0.525 | 261–270 |
| 28 | n100-maxmin-maxj-a20 | madrid_n100_k3 | maxmin | 1004.21 | maxj | 502.10 | 20 | 1000 | 10 | 1928 | 17 | 502.1 | 0.525 | 271–280 |

Total C1: 14.14 s estimados.

## 2. Etapa C2 (opcional, aparte; sin hash hasta tener C1)

configuración = la mejor de C1 por N (p_opt, luego p_1%); hash tras C1

| N | anneal (µs) | qubits | llamadas | QPU est. (s) |
|---|---|---|---|---|
| 6 | 5 | 32 | 10 | 0.470 |
| 6 | 100 | 32 | 10 | 0.565 |
| 10 | 5 | 57 | 10 | 0.477 |
| 10 | 100 | 57 | 10 | 0.572 |
| 20 | 5 | 128 | 10 | 0.490 |
| 20 | 100 | 128 | 10 | 0.585 |

Total C2: 3.16 s estimados.

## Cómo se lanza (solo el usuario, en su terminal)

```
uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --backend qpu --stage C1
```

El script muestra el hash y pide teclearlo (`70b95e2f8d77b0b9`). Sin terminal interactivo, o con otro hash, no ejecuta nada. Es reanudable: las llamadas ya guardadas en `results/qpu/runs/` no se repiten. `--max-calls` limita las llamadas nuevas de esa ejecución.
