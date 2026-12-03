@echo off
rem Uygulamayi kurar ve demo veriyle acar (Windows). Ilk calistirma birkac dakika surer.
cd /d "%~dp0"
py -3.10 --version >nul 2>&1
if errorlevel 1 goto python_yok
if exist .venv\Scripts\python.exe goto ortam_var
echo Sanal ortam olusturuluyor...
py -3.10 -m venv .venv
if errorlevel 1 goto hata
:ortam_var
.venv\Scripts\python -c "import sys; sys.exit(sys.version_info[:2] != (3, 10))"
if errorlevel 1 goto surum_yanlis
fc /b requirements.txt .venv\.kurulu >nul 2>&1
if not errorlevel 1 goto paketler_tamam
echo Paketler kuruluyor (birkac dakika surebilir)...
.venv\Scripts\python -m pip install --only-binary :all: -r requirements.txt
if errorlevel 1 goto hata
copy /y requirements.txt .venv\.kurulu >nul
:paketler_tamam
.venv\Scripts\python -c "from egzersiz import model_indir; model_indir()"
if errorlevel 1 goto hata
if not exist demo_calisma xcopy demo_veri demo_calisma\ /e /i /q >nul
set EGZERSIZ_VERI=demo_calisma
set FIZYOTERAPIST_KODU=demo
set PYTHONUTF8=1
start "" /b cmd /c "timeout /t 5 >nul & start http://localhost:8501"
echo Uygulama aciliyor: http://localhost:8501  (kapatmak icin bu pencerede Ctrl+C)
.venv\Scripts\python -m streamlit run app.py --server.port 8501 --server.address localhost --server.headless true
pause
exit /b 0
:python_yok
echo Python 3.10 bulunamadi. python.org adresinden Python 3.10 kurun.
pause
exit /b 1
:surum_yanlis
echo .venv klasoru Python 3.10 ile kurulmamis. Klasoru silip yeniden calistirin.
pause
exit /b 1
:hata
echo Kurulum tamamlanamadi. Yukaridaki hata mesajina bakin.
pause
exit /b 1
