@echo off
rem Liga o KeyMiner GPU com o guardiao (religa sozinho se cair).
rem Pode fechar a janela com Ctrl-C para parar de vez.
cd /d "%~dp0"
python miner_gpu_guardiao.py
echo.
echo O guardiao encerrou. Aperte uma tecla para fechar.
pause >nul
