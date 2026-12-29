# SaGaWaa2 bypass

---

What is this?

soo, I had a problem, I have a watch: **Samsung galaxy watch active 2 (SM-R830)** and I needed to install some apps on it, but tizen os(for watches, on mine is *tizen 5.5.0.2*) is discontinued, I tried ofitial apps and *thats really an a piece of legacy shit*, you can't normally connect to the watch, you can't get certificate for the app, overall it looks and feels like shit, so I made this, SaGaWaa2_byp don't need root or samsung certs to install an app, you just need a watch connected to your wifi and developer mode on(and wifi debugging), that's it.

---

## How it Works?

first in `app/` directory, is laying your app. *For testing here is simple app with image and some text*

SaGaWaa2 is using `sdb` to connect to watch over wifi and bypasses `pkgmgr` and `security-manager` with one script

**This is tested and written only for Watch active 2 and tizen os 5.5.0.2, please be careful**

---

## How to use?

You need:

 - Galaxy Watch active 2 (**SM-R830**) 
 - on watch wifi debugging is on
 - pc(tested on arch linux) with python3 and wifi 
 - offitial `sdb` from Tizen Studio in 'PATH' (or set path to sdb with `SDB=/path/to/sdb`)

how to run in repo dir:
```bash
./install.sh --addr 192.168.1.XXX:XXX
```
*for me it was ./install.sh --addr 192.168.1.100:26101*

**on watch do not forget to accept debugging connection**

After first installization of new app, **REBOOT YOUR WATCH**, after reboot the app will show up in apps menu

After updates reboot is not needed

---

## Installer options:

```bash
./install.sh --no-launch          # install/update, but dont launch the app
./install.sh --force              # do not warn if model is not SM-R830
./install.sh --re-register        # re-add app in security-manager
ADDR=192.168.1.XXX:XXX ./install.sh
SDB=/path/to/sdb ./install.sh --addr 192.168.1.XXX:XXX
```

---

`sdb` is not included in this repo, cause it's a proprietary programm and you need to install it manually

---

made by sanchos from sanchos.su








