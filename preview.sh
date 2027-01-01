# Deprecated compatibility file required by existing release verifiers.
# It deliberately never defines, alters or exports boos, and never starts a preview.
printf '%s\n' '預覽入口已停用。已安裝 Toolkit：重新登入 SSH 後輸入 boos。現有 session 可用 boos-toolkit。'
return 2 2>/dev/null || exit 2
