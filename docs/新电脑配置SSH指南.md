# 新电脑配置 SSH 指南

> 适用场景：换了一台电脑，需要用 SSH 方式 clone 或 push 本项目仓库 `git@github.com:tutu207-bat/jingdian-map.git`。
> 如果只是想在别的电脑上**只读查看**代码，本仓库是 Public，直接用 HTTPS 地址 clone 即可，**无需配置 SSH**：
> ```bash
> git clone https://github.com/tutu207-bat/jingdian-map.git
> ```
> 只有需要 **push（写入）** 时才必须配 SSH key。

---

## 整体流程

1. 生成密钥对 → 2. 复制公钥 → 3. 添加到 GitHub → 4. 测试连接 → 5. clone 仓库

---

## 第 1 步：生成密钥对

在新电脑上打开 Git Bash（或终端），执行：

```bash
mkdir -p ~/.ssh
ssh-keygen -t ed25519 -C "workbuddy-github" -f ~/.ssh/id_ed25519 -N ""
```

- `-t ed25519`：使用 ed25519 算法，安全且兼容。
- `-C "workbuddy-github"`：密钥备注，随便填，仅用于识别。
- `-N ""`：不设密码短语，一路回车即可。

> 若提示 `id_ed25519 already exists`，说明这台电脑已有密钥。可选择不覆盖、直接用现有公钥（跳到第 2 步），或换一个文件名生成。

## 第 2 步：复制公钥

```bash
cat ~/.ssh/id_ed25519.pub
```

输出是一整行，形如：

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... workbuddy-github
```

复制这**一整行**（含开头的 `ssh-ed25519` 和末尾的备注）。

## 第 3 步：添加到 GitHub

1. 打开 https://github.com/settings/keys
2. 点击 **New SSH key**
3. Title：填 `workbuddy-github` 或任意备注
4. Key type：选 **Authentication Key**
5. Key：粘贴第 2 步复制的公钥
6. 点击 **Add SSH key**

## 第 4 步：测试连接

```bash
ssh -T git@github.com
```

- 首次连接会询问是否信任主机，输入 `yes` 回车。
- 成功标志：
  ```
  Hi tutu207-bat! You've successfully authenticated, but GitHub does not provide shell access.
  ```
  出现这句即表示认证通过（提示不能提供 shell 是正常的，不代表失败）。

## 第 5 步：clone 仓库

在你想存放项目的目录下执行：

```bash
git clone git@github.com:tutu207-bat/jingdian-map.git
```

clone 完成后进入项目目录即可使用：

```bash
cd jingdian-map
git log --oneline
```

会得到完整代码与全部提交历史。

---

## 常见问题

| 现象 | 原因与解决 |
|---|---|
| `Permission denied (publickey)` | 公钥未添加成功，或本地用的是另一把私钥。重做第 2、3 步，确认 `cat ~/.ssh/id_ed25519.pub` 的内容已完整粘贴到 GitHub。 |
| `Are you sure you want to continue connecting` | 首次连接正常提示，输入 `yes` 即可。 |
| `git: 'logs' is not a git command` | 没有 `git logs` 这个命令，查日志用 `git log`；查引用变动用 `git reflog`。 |
| `not a git repository` | 当前目录不是仓库根。先 `cd` 到含 `.git` 的目录再执行 git 命令。 |
| 想换用 HTTPS 方式 | 执行 `git remote set-url origin https://github.com/tutu207-bat/jingdian-map.git`，之后 push 会用账号密码 / Token 认证，不再依赖 SSH。 |

---

## 安全提示

- 私钥（`~/.ssh/id_ed25519`，无 `.pub` 后缀）**绝不外传、绝不提交到 Git**。
- 只有公钥（`.pub`）才添加到 GitHub。
- 若怀疑私钥泄露，立即在 GitHub 删除对应公钥并重新生成一对。
