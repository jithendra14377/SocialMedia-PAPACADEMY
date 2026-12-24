@echo off
cd /d "%~dp0"
echo Copying the last 5 files of the update...
set BAD=0
attrib -R "aiagentbackend\social_adapters.py"
copy /Y "_finish_update\1.new" "aiagentbackend\social_adapters.py" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\moderation\page.tsx"
copy /Y "_finish_update\2.new" "aiagentfrontend\app\admin\moderation\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\workflows\page.tsx"
copy /Y "_finish_update\3.new" "aiagentfrontend\app\admin\workflows\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\app\dashboard\page.tsx"
copy /Y "_finish_update\4.new" "aiagentfrontend\app\app\dashboard\page.tsx" >nul || set BAD=1
attrib -R "aiagentbackend\content_types.py"
copy /Y "_finish_update\5.new" "aiagentbackend\content_types.py" >nul || set BAD=1
if "%BAD%"=="1" (
  echo Something could not be copied. Close VS Code and run this file again.
  pause
  exit /b 1
)
rmdir /S /Q _finish_update
echo Done. Now restart the backend and the frontend.
pause
(goto) 2>nul & del "%~f0"
