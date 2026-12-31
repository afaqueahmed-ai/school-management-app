# App ko online chalana (PythonAnywhere, HTTPS ke saath)

Aap ka address hoga: `https://USERNAME.pythonanywhere.com`
Neeche har jagah `USERNAME` ki jagah apna PythonAnywhere username likhein.

## Plan

| | Free (Beginner) | Developer (paid) |
|---|---|---|
| Qeemat | $0 | $10 mahana |
| HTTPS | Haan | Haan |
| Disk | 512 MB | 5 GB |
| Web workers | 1 | 3 |
| Apna domain | Nahi | Haan |
| Expiry | Har mahine renew karni hoti hai | |

Free plan test karne ke liye theek hai. Poore school ke roz istemal ke liye paid plan lein.
Qeemat aur limits badal sakti hain: https://www.pythonanywhere.com/pricing/

## Steps

1. https://www.pythonanywhere.com par account banayein. Username hi aap ke address mein aayega.
2. **Files** tab mein `school_app.zip` upload karein.
3. **Consoles** tab se **Bash** kholein aur chalayein:

       unzip school_app.zip
       cd school_app
       python3 setup_online.py

   Ab admin ka mazboot password rakhein (kam az kam 10 characters). Likhte waqt nazar nahi aayega.
4. **Web** tab > **Add a new web app** > **Manual configuration** > koi Python 3.10 ya us se naya version.
   (Flask ya Django na chunein.)
5. Web tab mein **WSGI configuration file** ka link kholein, sab kuch mita kar yeh likhein aur Save karein:

       import sys
       sys.path.insert(0, "/home/USERNAME/school_app")
       from wsgi import application

6. Web tab mein **Force HTTPS** on karein.
7. Upar **Reload** button dabayein, phir `https://USERNAME.pythonanywhere.com` kholein aur `admin` se login karein.
8. **Staff** page par classes aur teachers, phir **Students** page par students aur parents add karein.
9. Parents ko address aur un ka username/password dein. Phone par browser menu > **Add to Home screen**.

## Baad mein

* **Free plan:** har mahine Web tab par expiry aage barhane wala button dabayein, warna site band ho jayegi.
* **Backup:** Bash mein `cd school_app` phir `python3 backup.py`. `backups` folder ki file apne computer par
  download karte rahein. Is mein bachon ka data hai, is liye mehfooz jagah rakhein.
* **App update:** nayi ZIP upload karein, `unzip -o school_app.zip` chalayein, phir **Reload**.
  `data` folder (aap ka record) waisa hi rehta hai.
* **Admin password bhool gaye:** `python3 setup_online.py` dobara chalayein.
* **Time zone:** app Pakistan time istemal karti hai. Badalna ho to `wsgi.py` mein `Asia/Karachi` badlein.
* **Masla ho:** Web tab mein **Error log** dekhein.

`start.bat` aur demo logins (`admin123` waghera) sirf apne computer par test ke liye hain. Online site par demo accounts nahi bante.
