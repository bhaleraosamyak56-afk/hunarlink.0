import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { IconCheck, IconShield } from '../components/LineIcons.jsx';
import { PRIVACY_EMAIL } from '../utils/contact.js';
import './PrivacyPromisePage.inline.css';

const COPY = {
  en: {
    langLabel: 'English',
    badge: 'DPDP Act 2023 Compliant • Plain-Language Privacy Notice',
    title: 'Your Privacy Promise on HunarLink',
    subtitle:
      'Built for Jammu & Kashmir’s artisans and collectors worldwide. We collect only what is necessary to craft, verify GI provenance, and deliver your heirloom safely.',
    cards: [
      {
        heading: '1. Data We Collect & Why (Purpose Limitation)',
        items: [
          'Buyers: Name, email, delivery addresses, and order history to process orders and issue GI Ownership Passports.',
          'Artisans: Workshop name, craft specialty, district cluster, and verification document (stripped of EXIF/GPS photo metadata before storage).',
          'Reviews: You can hide your name & city anytime with “Post anonymously as Anonymous Collector”.'
        ]
      },
      {
        heading: '2. Zero Raw Card Data & No Escrow Holding',
        items: [
          'HunarLink never sees, handles, or stores your card number or CVV (PCI-DSS SAQ-A via Razorpay Hosted Checkout) or Cash-on-Delivery confirmation.',
          'Admin portals never expose database password hashes or unwatermarked KYC identity previews.'
        ]
      },
      {
        heading: '3. Age Policy (18+ Confirmation)',
        items: [
          'In line with Section 9 of India’s Digital Personal Data Protection (DPDP) Act 2023, HunarLink accounts and artisan onboarding require users to be 18 years of age or older.'
        ]
      },
      {
        heading: '4. Your DPDP Rights (Access, Correction, Export, Erasure)',
        items: [
          'Export a full machine-readable JSON copy of your profile, addresses, orders, reviews, and consent history from My Profile.',
          'Withdraw optional marketing or analytics consent with one click without affecting orders.',
          'Permanently delete your account and purge saved addresses and consent records from My Profile.'
        ]
      }
    ],
    grievanceTitle: 'Grievance & Data Protection Officer',
    grievanceBody:
      `Questions or data-erasure requests? Email our DPDP Grievance Desk at ${PRIVACY_EMAIL} (response target: 72 hours, maximum statutory window: 30 days).`,
    ctaProfile: 'Manage Privacy & Export Data',
    ctaHome: 'Return to Marketplace'
  },
  hi: {
    langLabel: 'हिन्दी (Hindi)',
    badge: 'DPDP अधिनियम 2023 अनुपालन • सरल गोपनीयता सूचना',
    title: 'HunarLink पर आपकी गोपनीयता का वादा',
    subtitle:
      'जम्मू और कश्मीर के कारीगरों और खरीदारों के लिए निर्मित। हम केवल वही जानकारी लेते हैं जो ऑर्डर डिलीवरी और GI प्रमाणपत्र के लिए आवश्यक है।',
    cards: [
      {
        heading: '1. हम कौन-सा डेटा लेते हैं और क्यों',
        items: [
          'खरीदार: नाम, ईमेल, डिलीवरी पता और ऑर्डर इतिहास (केवल ऑर्डर और GI पासपोर्ट जारी करने हेतु)।',
          'कारीगर: कार्यशाला का नाम, शिल्प श्रेणी, जिला और सत्यापन दस्तावेज़ (स्टोर करने से पहले फोटो से GPS/EXIF मेटाडेटा हटाया जाता है)।',
          'समीक्षाएँ: आप अपना नाम व शहर छुपाकर “Anonymous Collector” के रूप में समीक्षा लिख सकते हैं।'
        ]
      },
      {
        heading: '2. कार्ड नंबर/CVV संग्रहण नहीं',
        items: [
          'HunarLink कभी भी आपका कार्ड नंबर या CVV संग्रहीत नहीं करता। ऑनलाइन भुगतान सीधे Razorpay होस्टेड चेकआउट द्वारा सुरक्षित रूप से प्रोसेस होता है।',
          'एडमिन पैनल में कोई पासवर्ड हैश प्रदर्शित नहीं किया जाता।'
        ]
      },
      {
        heading: '3. आयु नीति (18+)',
        items: [
          'DPDP अधिनियम 2023 की धारा 9 के अनुसार, खाता बनाने और कारीगर पंजीकरण के लिए उपयोगकर्ता की आयु 18 वर्ष या अधिक होना आवश्यक है।'
        ]
      },
      {
        heading: '4. आपके अधिकार (डेटा एक्सपोर्ट व खाता विलोपन)',
        items: [
          'My Profile में जाकर आप अपने पूरे डेटा की JSON कॉपी डाउनलोड कर सकते हैं।',
          'आप किसी भी समय मार्केटिंग या एनालिटिक्स सहमति वापस ले सकते हैं या अपना खाता स्थायी रूप से हटा सकते हैं।'
        ]
      }
    ],
    grievanceTitle: 'शिकायत एवं डेटा संरक्षण अधिकारी',
    grievanceBody:
      `डेटा से जुड़े किसी भी प्रश्न या शिकायत के लिए ${PRIVACY_EMAIL} पर संपर्क करें (लक्षित उत्तर समय: 72 घंटे)।`,
    ctaProfile: 'डेटा एक्सपोर्ट व सेटिंग्स खोलें',
    ctaHome: 'मार्केटप्लेस पर लौटें'
  },
  ks: {
    langLabel: 'کٲشُر / Kashmiri',
    badge: 'DPDP ایکٹ 2023 • سادہ رازداری نوٹس (Kashmiri)',
    title: 'HunarLink پیٹھ تُہنز رازداری ہُند وعدہ',
    subtitle:
      'جموں تہٕ کشمیر کؠن کارؠگرن تہٕ خریٖدارن باپتھ۔ اسہِ چھےٚ صرف سۄ معلومات رٹان یۄس تُہند آرڈر واتناونہٕ تہٕ GI سندِ باپتھ ضروری چھےٚ۔',
    cards: [
      {
        heading: '1. ضروری معلومات تہٕ حفاظت',
        items: [
          'خریٖدار: ناو، ای میل تہٕ پتہ صرف ڈلیوری تہٕ GI پاسپورٹ باپتھ۔',
          'کارؠگر: کارخانہٕ تہٕ دستاویز (تصویر منٛز GPS/EXIF معلومات چھُ محفوظ کرنہٕ برٛونٛہہ صاف کرنہٕ یوان)۔',
          'ریویو: تُہؠ ہؠکِو پنُن ناو تہٕ شہر لُکٲوِتھ ریویو لؠکھتھ۔'
        ]
      },
      {
        heading: '2. بینک کارڈ تہٕ ادائیگی ہٕنٛز حفاظت',
        items: [
          'HunarLink چھُ نہٕ زانٛہہ تہِ کارڈ نمبر یا CVV جمع کران۔ آن لائن ادائیگی چھےٚ Razorpay محفوظ چیک آؤٹ ذٔریعہٕ گژھان۔'
        ]
      },
      {
        heading: '3. 18+ عمر ہٕنٛز شرط',
        items: [
          'قانون مطٲبق، HunarLink اکاؤنٹ بناونہٕ باپتھ گژھِ صارف کم از کم 18 وُہُر آسن۔'
        ]
      },
      {
        heading: '4. تُہند حق (JSON ڈاؤنلوڈ تہٕ اکاؤنٹ مؠٹاون)',
        items: [
          'My Profile منٛز گٔژھتھ ہؠکِو تُہؠ پنُن سٲری ڈیٹا ڈاؤنلوڈ کٔرتھ یا اکاؤنٹ ہمیشہٕ باپتھ ختم کٔرتھ۔'
        ]
      }
    ],
    grievanceTitle: 'رازداری مدد تہٕ شکایت',
    grievanceBody:
      `مدد باپتھ لؠکھِو ${PRIVACY_EMAIL} پیٹھ (72 گھنٹن اندر جواب)۔`,
    ctaProfile: 'پروفائل تہٕ ڈیٹا کنٹرول',
    ctaHome: 'واپس دکانس پیٹھ'
  }
};

export default function PrivacyPromisePage() {
  const [lang, setLang] = useState('en');
  const content = COPY[lang] || COPY.en;
  const isRtl = lang === 'ks';

  return (
    <main
      id="main-content"
      dir={isRtl ? 'rtl' : 'ltr'} className="pages-privacypromisepage-static-001">
      <div className="pages-privacypromisepage-static-002">
        <span className="pages-privacypromisepage-static-003">
          <IconShield size={14} />
          {content.badge}
        </span>

        <div  role="group" aria-label="Notice Language" className="pages-privacypromisepage-static-004">
          {Object.entries(COPY).map(([code, entry]) => (
            <button
              key={code}
              type="button"
              onClick={() => setLang(code)}
              className="pages-privacypromisepage-static-005" style={{ border: lang === code ? '1px solid var(--color-legacy-0b3a26)' : '1px solid var(--color-legacy-rgb-71aed093aa)', background: lang === code ? 'var(--color-legacy-0b3a26)' : 'var(--color-legacy-fff)', color: lang === code ? 'var(--color-legacy-fff)' : 'var(--color-pdp-forest)' }}>
              {entry.langLabel}
            </button>
          ))}
        </div>
      </div>

      <h1 className="pages-privacypromisepage-static-006">
        {content.title}
      </h1>
      <p className="pages-privacypromisepage-static-007" >
        {content.subtitle}
      </p>

      <div className="pages-privacypromisepage-static-008" >
        {content.cards.map((card) => (
          <section
            key={card.heading} className="pages-privacypromisepage-static-009">
            <h2 className="pages-privacypromisepage-static-010">
              {card.heading}
            </h2>
            <ul className="pages-privacypromisepage-static-011" >
              {card.items.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <section className="pages-privacypromisepage-static-012">
        <h2 className="pages-privacypromisepage-static-013" >
          {content.grievanceTitle}
        </h2>
        <p className="pages-privacypromisepage-static-014" >
          {content.grievanceBody}
        </p>
      </section>

      <div className="pages-privacypromisepage-static-015" >
        <Link
          to="/profile"
          className="btn-primary-forest pages-privacypromisepage-static-016">
          <IconCheck size={15} />
          {content.ctaProfile}
        </Link>
        <Link
          to="/terms"
          className="btn-orange-outline pages-privacypromisepage-static-017">
          Terms &amp; Refund SLA
        </Link>
        <Link
          to="/"
          className="btn-orange-outline pages-privacypromisepage-static-017">
          {content.ctaHome}
        </Link>
      </div>
    </main>
  );
}
