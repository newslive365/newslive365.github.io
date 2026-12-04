# NewsLive365

एक हिंदी समाचार वेबसाइट (होम, देश, दुनिया, खेल, मनोरंजन, बिजनेस, टेक्नोलॉजी) जो अपने आप हर 30 मिनट में
ताज़ा खबरों से अपडेट होती है — बिना किसी सर्वर या पेड API के, सिर्फ GitHub Pages + GitHub Actions से।

## यह कैसे काम करता है

```
index.html / style.css / app.js   → स्टैटिक वेबसाइट (वही news-data.json पढ़ती है)
news-data.json                    → वर्तमान खबरों का डेटा (हर बार ऑटो-जेनरेट होता है)
scripts/fetch_news.py             → Google News के हिंदी RSS फ़ीड से हेडलाइन, छोटा सार,
                                     स्रोत का नाम और मूल लिंक निकालकर news-data.json लिखता है
.github/workflows/update-news.yml → हर 30 मिनट में fetch_news.py को अपने आप चलाता है और
                                     बदला हुआ news-data.json रीपो में कमिट/पुश कर देता है —
                                     जिससे GitHub Pages खुद-ब-खुद नई खबरों के साथ दोबारा डिप्लॉय हो जाता है
```

पूरी खबर कभी कॉपी नहीं होती — सिर्फ हेडलाइन, एक छोटा सार और मूल स्रोत का लिंक दिखाया जाता है,
ताकि पाठक पूरी खबर पढ़ने के लिए असली वेबसाइट पर जाएँ।

## लाइव कैसे करें (5 मिनट)

1. GitHub पर **newslive365** नाम से एक नया public repository बनाएं।
2. इस फ़ोल्डर की सभी फ़ाइलें उसमें push करें:
   ```bash
   git init
   git add .
   git commit -m "Initial NewsLive365 site"
   git branch -M main
   git remote add origin https://github.com/<आपका-username>/newslive365.git
   git push -u origin main
   ```
3. Repo की **Settings → Pages** में जाकर **Deploy from a branch** चुनें, branch = `main`, folder = `/ (root)`।
   कुछ मिनट बाद साइट यहां लाइव होगी: `https://<आपका-username>.github.io/newslive365/`
4. Repo की **Settings → Actions → General → Workflow permissions** में
   **"Read and write permissions"** चुनें और सेव करें (ताकि Action बदली हुई news-data.json को
   वापस रीपो में push कर सके)।
5. बस — `.github/workflows/update-news.yml` हर 30 मिनट में अपने आप चलेगा और खबरें ताज़ा करता रहेगा।
   पहली बार तुरंत चलाने के लिए repo के **Actions** टैब में जाकर **"Auto-update news"** workflow को
   **Run workflow** बटन से मैन्युअल भी चला सकते हैं।

## स्थानीय रूप से टेस्ट करना

```bash
python3 scripts/fetch_news.py   # news-data.json को ताज़ा खबरों से भर देगा
python3 -m http.server 8000     # फिर ब्राउज़र में http://localhost:8000 खोलें
```

## आगे क्या जोड़ सकते हैं

- हर खबर की अपनी तस्वीर — Google News RSS में `<media:content>` टैग से इमेज लिंक भी मिलता है,
  चाहें तो `scripts/fetch_news.py` में उसे पार्स करके `news-data.json` में जोड़ा जा सकता है।
- `FEEDS` dict में अपनी पसंद के और टॉपिक/शहर जोड़कर नई श्रेणियाँ बनाई जा सकती हैं
  (जैसे `"politics"`, `"up-bihar"` आदि — बस matching RSS query URL चाहिए)।
- AdSense: आपके पास पहले से एक AdSense खाता है — `index.html` के `<head>` में उसका कोड जोड़कर
  विज्ञापन लगाए जा सकते हैं, जैसे आपकी बाकी साइटों पर है।
