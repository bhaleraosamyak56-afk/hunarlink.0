import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { IconCheck, IconShield } from '../components/LineIcons.jsx';
import './ArtisanCardPage.inline.css';

/* ==========================================================================
   ArtisanCardPage — how to get an Artisan (Pehchan) Card
   --------------------------------------------------------------------------
   Two kinds of artisan arrive here:

     GI certified        the certificate path already ran, the card exists
     not GI certified    there may be no card at all yet

   The second group is the reason this page exists. HunarLink cannot issue a
   government card and cannot embed the government portal -- indian.handicrafts
   .gov.in authenticates with an Aadhaar OTP and sends headers that forbid
   being framed, so an iframe here would render a blank box. What this page can
   do honestly is explain the two paths, link out to the official registration
   page in a new tab, and list the documents to gather before starting.

   Three languages, matching the privacy notice: English, Hindi, and Kashmiri
   (which reads right-to-left). The Hindi and Kashmiri text deliberately keeps
   technical terms -- Aadhaar, OTP, IFSC, Pehchan card, District Industries
   Centre -- in Latin script where translating them would make them harder to
   recognise on the government's own form.
   ========================================================================== */

/* The only official registration page. Every language points here. */
const REGISTER_URL = 'https://indian.handicrafts.gov.in/en/users/new-artisans-registration';

const COPY = {
  en: {
    langLabel: 'English',
    badge: 'Office of the Development Commissioner (Handicrafts) • Ministry of Textiles',
    title: 'Getting your Artisan Card',
    subtitle:
      'The Artisan Card — also called the Pehchan Card — is a free photo identity card issued by the Government of India to handicraft artisans. It proves you are a practising crafts person, and it is what banks, schemes and fair organisers ask to see. HunarLink does not issue this card. These are the two paths, and what you need before you start.',
    paths: [
      {
        tag: 'GI certified',
        title: 'You already have a GI certificate',
        body:
          'The GI certificate covers your craft, and your artisan card will already exist with it. Nothing is required from you here — your HunarLink listing uses the GI certificate as its proof of authenticity.',
        action: null
      },
      {
        tag: 'Not GI certified',
        title: 'You do not have a GI certificate',
        body:
          'This does not stop you selling on HunarLink, but you will need a basic Artisan (Pehchan) Card to be recognised. Register on the Government of India portal — it is free, and the card belongs to you, not to HunarLink. You can list your craft on HunarLink in the meantime.',
        action: 'Apply for your artisan card on the official portal'
      }
    ],
    docsTitle: 'Documents to keep ready',
    docsIntro:
      'Gather these before opening the form. The registration sends an OTP to your Aadhaar-linked mobile number, so the whole process depends on that number being current.',
    documents: [
      {
        title: 'Aadhaar card',
        body:
          'The application is verified with an OTP sent to the mobile number linked to your Aadhaar. If that number is old or inactive, update it at an Aadhaar centre first, or the registration cannot complete.'
      },
      {
        title: 'Proof of date of birth',
        body: 'Aadhaar, a birth certificate, or a school leaving certificate.'
      },
      {
        title: 'Bank passbook, first page',
        body:
          'The account holder name, account number and IFSC code must be readable. A cancelled cheque works too.'
      },
      {
        title: 'Passport-size photograph',
        body: 'A recent colour photograph, taken against a plain background.'
      },
      {
        title: 'Signature',
        body: 'A scanned copy of your signature, or a thumb impression.'
      }
    ],
    afterTitle: 'What happens after you apply',
    afterSteps: [
      'You submit the form and receive a reference number — keep it.',
      'Your local handicrafts office (usually the District Industries Centre) verifies the details, sometimes with a visit to your workshop.',
      'Once approved, your card is issued with a unique artisan number. It can then be used on HunarLink as proof of your craft.'
    ],
    caution:
      'The card is free. Be cautious of anyone charging a fee for the application itself — official Common Service Centres may charge a small form-filling fee, but the government does not.',
    ctaSeller: 'Back to the Seller Workspace',
    ctaContact: 'Ask us a question'
  },

  hi: {
    langLabel: 'हिन्दी (Hindi)',
    badge: 'विकास आयुक्त कार्यालय (हस्तशिल्प) • वस्त्र मंत्रालय, भारत सरकार',
    title: 'अपना आर्टिज़न कार्ड कैसे पाएं',
    subtitle:
      'आर्टिज़न कार्ड — जिसे पहचान कार्ड भी कहा जाता है — भारत सरकार द्वारा हस्तशिल्प कारीगरों को दिया जाने वाला निःशुल्क फोटो पहचान पत्र है। यह साबित करता है कि आप एक सक्रिय कारीगर हैं, और बैंक, सरकारी योजनाएं तथा मेलों के आयोजक इसे देखना चाहते हैं। यह कार्ड HunarLink नहीं बनाता। नीचे दो रास्ते हैं, और शुरू करने से पहले आपको क्या चाहिए।',
    paths: [
      {
        tag: 'GI प्रमाणित',
        title: 'आपके पास पहले से GI प्रमाणपत्र है',
        body:
          'GI प्रमाणपत्र आपके शिल्प को प्रमाणित करता है, और आर्टिज़न कार्ड उसी के साथ होता है। यहां आपको कुछ करने की ज़रूरत नहीं — HunarLink पर आपकी लिस्टिंग के लिए GI प्रमाणपत्र ही प्रामाणिकता का सबूत है।',
        action: null
      },
      {
        tag: 'GI प्रमाणित नहीं',
        title: 'आपके पास GI प्रमाणपत्र नहीं है',
        body:
          'इससे HunarLink पर बेचने में कोई रुकावट नहीं, लेकिन पहचान के लिए आपको बुनियादी आर्टिज़न (पहचान) कार्ड चाहिए होगा। भारत सरकार के पोर्टल पर पंजीकरण करें — यह निःशुल्क है, और कार्ड आपका होता है, HunarLink का नहीं। तब तक आप HunarLink पर अपना शिल्प सूचीबद्ध कर सकते हैं।',
        action: 'सरकारी पोर्टल पर अपना आर्टिज़न कार्ड के लिए आवेदन करें'
      }
    ],
    docsTitle: 'ये दस्तावेज़ तैयार रखें',
    docsIntro:
      'फॉर्म खोलने से पहले ये इकट्ठा कर लें। पंजीकरण आपके Aadhaar से जुड़े मोबाइल नंबर पर OTP भेजता है, इसलिए पूरी प्रक्रिया इस बात पर निर्भर है कि वह नंबर चालू हो।',
    documents: [
      {
        title: 'Aadhaar कार्ड',
        body:
          'आवेदन का सत्यापन आपके Aadhaar से जुड़े मोबाइल नंबर पर भेजे गए OTP से होता है। यदि वह नंबर पुराना या बंद है, तो पहले Aadhaar केंद्र जाकर उसे बदलवाएं, वरना पंजीकरण पूरा नहीं होगा।'
      },
      {
        title: 'जन्म तिथि का प्रमाण',
        body: 'Aadhaar, जन्म प्रमाणपत्र, या स्कूल छोड़ने का प्रमाणपत्र।'
      },
      {
        title: 'बैंक पासबुक का पहला पन्ना',
        body:
          'खाताधारक का नाम, खाता संख्या और IFSC कोड स्पष्ट पढ़ा जाना चाहिए। कैंसिल चेक भी चलेगा।'
      },
      {
        title: 'पासपोर्ट साइज़ फोटो',
        body: 'हाल में खींची गई रंगीन फोटो, सादी पृष्ठभूमि पर।'
      },
      {
        title: 'हस्ताक्षर',
        body: 'आपके हस्ताक्षर की स्कैन की हुई कॉपी, या अंगूठे का निशान।'
      }
    ],
    afterTitle: 'आवेदन के बाद क्या होता है',
    afterSteps: [
      'आप फॉर्म जमा करते हैं और एक संदर्भ संख्या पाते हैं — उसे संभाल कर रखें।',
      'आपका स्थानीय हस्तशिल्प कार्यालय (आमतौर पर जिला उद्योग केंद्र) विवरण की जांच करता है, कभी-कभी आपकी कार्यशाला पर आकर भी।',
      'मंजूरी के बाद आपको एक विशिष्ट कारीगर संख्या वाला कार्ड मिलता है। फिर इसे HunarLink पर अपने शिल्प के प्रमाण के रूप में इस्तेमाल किया जा सकता है।'
    ],
    caution:
      'यह कार्ड निःशुल्क है। यदि कोई आवेदन के लिए पैसे मांगे तो सावधान रहें — सरकारी कॉमन सर्विस सेंटर फॉर्म भरने का छोटा शुल्क ले सकते हैं, लेकिन सरकार नहीं लेती।',
    ctaSeller: 'वापस सेलर वर्कस्पेस पर जाएं',
    ctaContact: 'हमसे सवाल पूछें'
  },

  ks: {
    langLabel: 'کٲشُر / Kashmiri',
    badge: 'ڈویلپمنٹ کمشنر ہُنٛد دفتر (دستکاری) • وزارتِ ٹیکسٹائل، ہِندوستان',
    title: 'تُہنٛد آرٹیزن کارڈ کِتھ کِنہٕ وٲتِو',
    subtitle:
      'آرٹیزن کارڈ — یُس پہچان کارڈ تہِ ونان چھُ — ہِندوستانہٕ حکوٗمت چھُ دستکارن نِش مُفت دِوان۔ یہ چھُ ثٲبت کراوان زِ تُہؠ چھِو اَکھ کٲم کرن وول دستکار، تہٕ بینک، سرکاری سکیمہٕ تہٕ میلن ہِنٛد مُنتظمن چھِ یہ وُچھان۔ یہ کارڈ چھُ نہٕ HunarLink بناوان۔ یتہٕ چھِ زٕ راستہٕ، تہٕ شُروٗ کرنہٕ برونٛہہ تُہٕ چھُ کیا ضرورت۔',
    paths: [
      {
        tag: 'GI تصدیق شُدہ',
        title: 'تُہنٛدس نِش چھُ پہلے GI سرٹیفکیٹ',
        body:
          'GI سرٹیفکیٹ چھُ تُہنٛد ہُنر تصدیق کراوان، تہٕ آرٹیزن کارڈ چھُ تہِ اَمہِ سٟتؠ آسان۔ یتہٕ چھُ نہٕ تُہٕ کانٛہہ کرُن۔ HunarLink پیٹھ چھُ تُہنٛد GI سرٹیفکیٹ ہی اصلیت ہُنٛد ثبوت۔',
        action: null
      },
      {
        tag: 'GI تصدیق نہٕ شُدہ',
        title: 'تُہنٛدس نِش چھُ نہٕ GI سرٹیفکیٹ',
        body:
          'اَمہِ سٟتؠ چھُ نہٕ HunarLink پیٹھ وُنیٛن روکاوٕ، مگر پہچانہٕ باپتھ گژھِ تُہٕ بنیٲدی آرٹیزن (پہچان) کارڈ۔ ہِندوستانہٕ حکوٗمت ہِنٛدس پورٹلس پیٹھ چھِ رجسٹر کرُن — یہ چھُ مُفت، تہٕ کارڈ چھُ تُہنٛد، HunarLink ہُنٛد نہٕ۔ تمہِ دوران ہؠکِو تُہؠ HunarLink پیٹھ پنُن ہُنر درج کرُن۔',
        action: 'سرکاری پورٹلس پیٹھ آرٹیزن کارڈ باپتھ درخواست دِیو'
      }
    ],
    docsTitle: 'یہ دستاویز تیار تھٲوِو',
    docsIntro:
      'فارم کھولنہٕ برونٛہہ یہ کٹھہٕ کٔرِو۔ رجسٹریشن چھُ تُہنٛدس Aadhaar سٟتؠ جُڑِتھ موبائل نمبرس OTP کِس رُخ کراوان، تہٕ سٲری کارروٲئی چھےٚ اَمہِ نمبرس پیٹھ منحصر۔',
    documents: [
      {
        title: 'Aadhaar کارڈ',
        body:
          'درخواست چھےٚ تُہنٛدس Aadhaar سٟتؠ جُڑِتھ موبائل نمبرس پیٹھ آمتس OTP سٟتؠ تصدیق کَرنہٕ یوان۔ اگر وہ نمبر چھُ پرٲنہٕ یا بند، تہٕ گژھِ پہلے Aadhaar مرکزس پیٹھ تبدیٖل کٔرنہٕ، ورنہٕ رجسٹریشن چھےٚ نہٕ مُکمل گژھن۔'
      },
      {
        title: 'زأدٕ تٲریخ ہُنٛد ثبوت',
        body: 'Aadhaar، زأدٕ سرٹیفکیٹ، یا سکوٗل چھوڑنُک سرٹیفکیٹ۔'
      },
      {
        title: 'بینک پاس بُک ہُنٛد گۄڈنیُک صفہٕ',
        body:
          'کھاتہٕ دار ہُنٛد ناو، کھاتہٕ نمبر تہٕ IFSC کوڈ گژھِ صاف پڑنہٕ یِنہٕ۔ کینسل چیک تہِ ہؠکِو اِستعمال کٔرتھ۔'
      },
      {
        title: 'پاسپورٹ سائز فوٹو',
        body: 'ہٲلؠ کھینٛچمُت رنگین فوٹو، سادٕ پس منظرس پیٹھ۔'
      },
      {
        title: 'دستخط',
        body: 'تُہنٛد دستخط ہُنٛد سکین کَرنہٕ آمُت کاپی، یا انگُٮٹھ ہُنٛد نِشان۔'
      }
    ],
    afterTitle: 'درخواست پتہٕ کیا چھُ گژھان',
    afterSteps: [
      'تُہؠ چھِو فارم جمع کراوان تہٕ اَکھ حوالہٕ نمبر واتناوان — سُہ تھٲوِو سنبھالِتھ۔',
      'تُہنٛد مقٲمی دستکاری دفتر (عام طور جِلہِ صنعت مرکز) چھُ تفصیل جانچان، کُنہٕ وُنہٕ تُہنٛدس کارخانس پیٹھ تہِ یِوان۔',
      'منظوٗری پتہٕ چھُ تُہنٛدس نِش اَکھ خاص دستکار نمبر وول کارڈ یِوان۔ پتہٕ ہؠکِو یہ HunarLink پیٹھ پنُن ہُنر ہُنٛد ثبوت کِس طور اِستعمال کٔرتھ۔'
    ],
    caution:
      'یہ کارڈ چھُ مُفت۔ اگر کانٛہہ درخواستہٕ باپتھ پیٛسہ واتناوِ، تہٕ کٔرِو ہوشیار — سرکاری کامن سروس سینٹر ہؠکَن فارم بھرنُک لۄکُٹ فیس وٲتِتھ، مگر حکوٗمت چھےٚ نہٕ واتناوان۔',
    ctaSeller: 'واپس سیلر ورکسپیس پیٹھ',
    ctaContact: 'سٟتؠ سوال پرٕژِو'
  }
};

export default function ArtisanCardPage() {
  const [lang, setLang] = useState('en');
  const content = COPY[lang] || COPY.en;
  const isRtl = lang === 'ks';

  return (
    <main
      id="main-content"
      dir={isRtl ? 'rtl' : 'ltr'}
      lang={lang}
      className="pages-artisancard-static-001"
    >
      <div className="pages-artisancard-static-002">
        <span className="pages-artisancard-static-003">
          <IconShield size={14} />
          {content.badge}
        </span>
        <div role="group" aria-label="Page Language" className="pages-artisancard-static-027">
          {Object.entries(COPY).map(([code, entry]) => (
            <button
              key={code}
              type="button"
              onClick={() => setLang(code)}
              aria-pressed={lang === code}
              className={`pages-artisancard-static-028${lang === code ? ' is-active' : ''}`}
            >
              {entry.langLabel}
            </button>
          ))}
        </div>
      </div>

      <h1 className="pages-artisancard-static-004">{content.title}</h1>
      <p className="pages-artisancard-static-005">{content.subtitle}</p>

      <div className="pages-artisancard-static-006">
        {content.paths.map((path, i) => (
          <section
            key={path.tag}
            className={`pages-artisancard-static-007 pages-artisancard-static-007-${
              i === 0 ? 'gi' : 'plain'
            }`}
          >
            <span className="pages-artisancard-static-008">{path.tag}</span>
            <h2 className="pages-artisancard-static-009">{path.title}</h2>
            <p className="pages-artisancard-static-010">{path.body}</p>
            {path.action && (
              <a
                href={REGISTER_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-primary-forest pages-artisancard-static-011"
              >
                {path.action} ↗
              </a>
            )}
          </section>
        ))}
      </div>

      <section className="pages-artisancard-static-012">
        <h2 className="pages-artisancard-static-013">{content.docsTitle}</h2>
        <p className="pages-artisancard-static-014">{content.docsIntro}</p>
        <ul className="pages-artisancard-static-015">
          {content.documents.map((doc) => (
            <li key={doc.title} className="pages-artisancard-static-016">
              <span className="pages-artisancard-static-017" aria-hidden="true">
                <IconCheck size={13} />
              </span>
              <div>
                <strong className="pages-artisancard-static-018">{doc.title}</strong>
                <span className="pages-artisancard-static-019">{doc.body}</span>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="pages-artisancard-static-020">
        <h2 className="pages-artisancard-static-021">{content.afterTitle}</h2>
        <ol className="pages-artisancard-static-022">
          {content.afterSteps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <p className="pages-artisancard-static-023">{content.caution}</p>
      </section>

      <div className="pages-artisancard-static-024">
        <Link to="/seller" className="btn-primary-forest pages-artisancard-static-025">
          {content.ctaSeller}
        </Link>
        <Link to="/contact" className="btn-outline pages-artisancard-static-026">
          {content.ctaContact}
        </Link>
      </div>
    </main>
  );
}
