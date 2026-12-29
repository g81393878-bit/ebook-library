@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   บอทเพิ่ม eBook เล่มใหม่เข้าชั้นหนังสือ
echo ============================================
set /p MDFILE=ลากไฟล์ .md มาวางแล้วกด Enter: 
set /p BOOKID=รหัสโฟลเดอร์ (อังกฤษ เช่น book-02): 
set /p TITLE=ชื่อหนังสือ: 
set /p SUBTITLE=คำโปรยสั้น (เว้นว่างได้): 
set /p CATEGORY=หมวดหมู่ (เช่น คู่มือ How-to): 
if "%CATEGORY%"=="" set CATEGORY=คู่มือ How-to
python add_book.py "%MDFILE:"=%" --id "%BOOKID%" --title "%TITLE%" --subtitle "%SUBTITLE%" --category "%CATEGORY%"
echo.
pause
