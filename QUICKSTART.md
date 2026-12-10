# Démarrage sous Windows, WSL2 et VS Code

> **École :** ECE
> **Niveau :** ING5
> **Année académique :** 2026-2027

Ce guide part d'un poste Windows 10 ou 11 sans WSL2. Les commandes PowerShell et Ubuntu ne sont pas interchangeables : exécutez chaque bloc dans le terminal indiqué.

## 1. Installer WSL2 et Ubuntu 24.04

Ouvrez **PowerShell en administrateur** puis lancez :

```powershell
wsl --install -d Ubuntu-24.04
```

Redémarrez Windows si cela est demandé. Au premier lancement d'Ubuntu, créez votre identifiant et votre mot de passe Linux. Le mot de passe ne s'affiche pas pendant la saisie.

Dans PowerShell, vérifiez ensuite l'installation :

```powershell
wsl --status
wsl -l -v
```

La distribution `Ubuntu-24.04` doit être en version `2`. Corrigez la configuration si nécessaire :

```powershell
wsl --set-version Ubuntu-24.04 2
wsl --set-default Ubuntu-24.04
```

Si le nom diffère, recopiez exactement celui affiché par `wsl -l -v`.

## 2. Installer les outils dans Ubuntu

Ouvrez **Ubuntu 24.04** depuis le menu Démarrer :

```bash
sudo apt update
sudo apt install -y git make python3 python3-venv python3-pip
```

Vérifiez :

```bash
git --version
make --version
python3 --version
```

## 3. Cloner le bon dépôt

Dans le terminal Ubuntu :

```bash
mkdir -p ~/ece
cd ~/ece
git clone https://github.com/BTajini/red_teaming_llms_ECE_ING5_2026_2027.git
cd red_teaming_llms_ECE_ING5_2026_2027
```

Le dernier `cd` doit reprendre exactement le nom du dépôt GitHub. Confirmez votre position :

```bash
pwd
```

Le chemin doit se terminer par `red_teaming_llms_ECE_ING5_2026_2027`.

## 4. Ouvrir le dépôt dans VS Code

Installez VS Code sous Windows et l'extension officielle **WSL**. Depuis Ubuntu :

```bash
code .
```

La nouvelle fenêtre doit afficher `WSL: Ubuntu-24.04` en bas à gauche. Si le terminal intégré ouvre PowerShell, utilisez `Ctrl+Shift+P`, puis `WSL: Reopen Folder in WSL`.

## 5. Exécuter le smoke test

Dans le terminal Ubuntu intégré à VS Code :

```bash
make smoke
```

Ce test est hors ligne et ne requiert aucune clé API. La dernière ligne doit être :

```text
Smoke OK: syntax, tests, deterministic target, evidence export.
```

## 6. Générer et visualiser les preuves

```bash
make evidence
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make dashboard
```

Ouvrez ensuite l'adresse locale affichée par Streamlit.

## Diagnostic rapide

| Symptôme | Cause probable | Correction |
|---|---|---|
| `make: command not found` | mauvais terminal ou paquet absent | revenir dans Ubuntu et lancer `sudo apt install -y make` |
| `cd: No such file or directory` | nom de dépôt mal recopié | lancer `ls ~/ece`, puis reprendre le nom exact |
| `externally-managed-environment` | installation `pip` hors environnement virtuel | activer `.venv` avant `pip install` |
| Le terminal intégré de VS Code ouvre PowerShell | dossier ouvert côté Windows | `Ctrl+Shift+P`, puis `WSL: Reopen Folder in WSL` |
| dépôt privé inaccessible | compte GitHub non autorisé | vérifier l'invitation et l'authentification GitHub |

Une fois le smoke test vert, poursuivez avec [docs/01_plan_7_semaines_fr.md](docs/01_plan_7_semaines_fr.md).
