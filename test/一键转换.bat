@echo off
if "%~1"=="" (
    echo 请将 .md 或 .qmd 文件拖拽到此批处理图标上！
    pause
    exit
)
quarto render "%~1" --to docx
echo 转换完成！输出文件已存至当前目录。
pause