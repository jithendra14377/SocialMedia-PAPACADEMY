@echo off
cd /d "%~dp0"
echo Copying the last 11 files of the update...
set BAD=0
attrib -R "aiagentfrontend\app\admin\ai-models\page.tsx"
copy /Y "_finish_update\1.new" "aiagentfrontend\app\admin\ai-models\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\announcements\page.tsx"
copy /Y "_finish_update\2.new" "aiagentfrontend\app\admin\announcements\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\integrations\page.tsx"
copy /Y "_finish_update\3.new" "aiagentfrontend\app\admin\integrations\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\plans\page.tsx"
copy /Y "_finish_update\4.new" "aiagentfrontend\app\admin\plans\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\support\page.tsx"
copy /Y "_finish_update\5.new" "aiagentfrontend\app\admin\support\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\usage\page.tsx"
copy /Y "_finish_update\6.new" "aiagentfrontend\app\admin\usage\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\super\users\page.tsx"
copy /Y "_finish_update\7.new" "aiagentfrontend\app\super\users\page.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\components\AuthArt.tsx"
copy /Y "_finish_update\8.new" "aiagentfrontend\components\AuthArt.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\components\BrandLogo.tsx"
copy /Y "_finish_update\9.new" "aiagentfrontend\components\BrandLogo.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\components\LogoMark.tsx"
copy /Y "_finish_update\10.new" "aiagentfrontend\components\LogoMark.tsx" >nul || set BAD=1
attrib -R "aiagentfrontend\app\admin\settings\page.tsx"
copy /Y "_finish_update\11.new" "aiagentfrontend\app\admin\settings\page.tsx" >nul || set BAD=1
if "%BAD%"=="1" (
  echo Something could not be copied. Close VS Code and run this file again.
  pause
  exit /b 1
)
rmdir /S /Q _finish_update
echo Done. Now restart the backend and the frontend.
pause
(goto) 2>nul & del "%~f0"
