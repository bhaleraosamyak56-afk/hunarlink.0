import React from 'react';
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
   .gov.in authenticates with Aadhaar OTP and sends headers that forbid being
   framed, so an iframe here would render a blank box. What this page can do
   honestly is explain the two paths, link out to the official registration
   page in a new tab, and list the documents to gather before starting.

   Everything below is English, because the required fields on the official
   form (Aadhaar, bank passbook, date of birth) are not something to paraphrase
   across three languages and risk mistranslating. The page can be localised
   later once the copy is settled.
   ========================================================================== */

/* The only official registration page. Both links point here. */
const REGISTER_URL = 'https://indian.handicrafts.gov.in/en/users/new-artisans-registration';

/* Documents the Office of the DC (Handicrafts) asks for on the Pehchan /
   Artisan Identity Card application. Deliberately limited to what the
   department itself lists -- third-party guides also suggest craft photos,
   caste certificates and address proof, but scoping this to the official list
   avoids telling an artisan to produce paperwork that may not be asked for. */
const DOCUMENTS = [
  {
    title: 'Aadhaar card',
    body: 'The application is verified with an OTP sent to the mobile number linked to your Aadhaar. If that number is old or inactive, update it at an Aadhaar centre first, or the registration cannot complete.'
  },
  {
    title: 'Proof of date of birth',
    body: 'Aadhaar, a birth certificate, or a school leaving certificate.'
  },
  {
    title: 'Bank passbook, first page',
    body: 'The account holder name, account number and IFSC code must be readable. A cancelled cheque works too.'
  },
  {
    title: 'Passport-size photograph',
    body: 'A recent colour photograph, taken against a plain background.'
  },
  {
    title: 'Signature',
    body: 'A scanned copy of your signature, or a thumb impression.'
  }
];

const PATHS = [
  {
    tag: 'GI certified',
    tone: 'gi',
    title: 'You already have a GI certificate',
    body:
      'The GI certificate covers your craft, and your artisan card will already exist with it. Nothing is required from you here — your HunarLink listing uses the GI certificate as its proof of authenticity.',
    action: null
  },
  {
    tag: 'Not GI certified',
    tone: 'plain',
    title: 'You do not have a GI certificate',
    body:
      'This does not stop you selling on HunarLink, but you will need a basic Artisan (Pehchan) Card to be recognised. Register on the Government of India portal — it is free, and the card belongs to you, not to HunarLink. You can list your craft on HunarLink in the meantime.',
    action: 'Apply for your artisan card on the official portal'
  }
];

export default function ArtisanCardPage() {
  return (
    <main id="main-content" className="pages-artisancard-static-001">
      <div className="pages-artisancard-static-002">
        <span className="pages-artisancard-static-003">
          <IconShield size={14} />
          Office of the Development Commissioner (Handicrafts) &bull; Ministry of Textiles
        </span>
      </div>

      <h1 className="pages-artisancard-static-004">Getting your Artisan Card</h1>
      <p className="pages-artisancard-static-005">
        The Artisan Card — also called the Pehchan Card — is a free photo identity card issued by the
        Government of India to handicraft artisans. It proves you are a practising crafts person, and it
        is what banks, schemes and fair organisers ask to see. HunarLink does not issue this card. These
        are the two paths, and what you need before you start.
      </p>

      <div className="pages-artisancard-static-006">
        {PATHS.map((path) => (
          <section
            key={path.tag}
            className={`pages-artisancard-static-007 pages-artisancard-static-007-${path.tone}`}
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
        <h2 className="pages-artisancard-static-013">Documents to keep ready</h2>
        <p className="pages-artisancard-static-014">
          Gather these before opening the form. The registration sends an OTP to your Aadhaar-linked
          mobile number, so the whole process depends on that number being current.
        </p>
        <ul className="pages-artisancard-static-015">
          {DOCUMENTS.map((doc) => (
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
        <h2 className="pages-artisancard-static-021">What happens after you apply</h2>
        <ol className="pages-artisancard-static-022">
          <li>You submit the form and receive a reference number — keep it.</li>
          <li>
            Your local handicrafts office (usually the District Industries Centre) verifies the details,
            sometimes with a visit to your workshop.
          </li>
          <li>
            Once approved, your card is issued with a unique artisan number. It can then be used on
            HunarLink as proof of your craft.
          </li>
        </ol>
        <p className="pages-artisancard-static-023">
          The card is free. Be cautious of anyone charging a fee for the application itself — official
          Common Service Centres may charge a small form-filling fee, but the government does not.
        </p>
      </section>

      <div className="pages-artisancard-static-024">
        <Link to="/seller" className="btn-primary-forest pages-artisancard-static-025">
          Back to the Seller Workspace
        </Link>
        <Link to="/contact" className="btn-outline pages-artisancard-static-026">
          Ask us a question
        </Link>
      </div>
    </main>
  );
}
