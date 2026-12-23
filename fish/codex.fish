# 由 Fish 在第一次补全 codex 命令时加载。自动跟随当前 CLI 的版本。
if type -q codex
    codex completion fish | source
end
