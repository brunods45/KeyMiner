# Motor rápido (opcional) — núcleo compilado em C

Acelera a varredura em ~14× sobre a versão coincurve, usando aritmética da
secp256k1 em C com **batch inversion** de Montgomery (um inverso modular por
lote de 1024 chaves em vez de um por chave).

- `kmcore.c` — o código-fonte (aberto e auditável). SHA-256 + RIPEMD-160 +
  aritmética de corpo (mod p) + pontos da curva + varredura em lote.
- `build.ps1` — compila `kmcore.dll` com o MSVC (Visual Studio, workload C++).
- `test_field.py` / `test_point.py` / `test_batch.py` — verificam o núcleo
  **bit a bit** contra a referência em Python puro e a `coincurve`.

## Como ativar
1. `powershell -ExecutionPolicy Bypass -File build.ps1`
2. Rode o minerador normalmente. Ele detecta `fast/kmcore.dll` sozinho e mostra
   `Engine : compiled C + batch inversion (fastest)` no início.

Se o `.dll` não existir (ou em Linux/Mac sem build), o minerador cai
automaticamente para a `coincurve` e, sem ela, para o Python puro. O resultado
é idêntico — o motor rápido foi verificado contra a referência.

> O binário `kmcore.dll` NÃO vai no repositório (fica em `.gitignore`): para
> manter a transparência, cada um compila a partir do código-fonte acima.
