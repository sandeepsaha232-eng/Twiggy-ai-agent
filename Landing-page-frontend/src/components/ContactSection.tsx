import { CheckCircle2, Clock, Mail, MapPin, Phone } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { validateContactForm } from '../utils/cart';

interface ContactSectionProps {
  onNavigate: (sectionId: string) => void;
}

export function ContactSection({ onNavigate }: ContactSectionProps) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submittedName, setSubmittedName] = useState<string | null>(null);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const nextErrors = validateContactForm({ name, email, message });
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmittedName(name.trim());
    setName('');
    setEmail('');
    setMessage('');
  };

  return (
    <footer
      id="contact"
      className="scroll-mt-20 bg-[#0d1e08] border-t border-white/[0.07] pt-20 pb-10"
    >
      <div className="max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 pb-16 border-b border-white/[0.08]">
          {/* Left Info Column */}
          <div className="lg:col-span-5 flex flex-col justify-between">
            <div>
              <p className="text-[13.5px] font-medium text-[#95b87e] mb-2.5">
                Contact
              </p>
              <h2 className="font-display-serif text-[clamp(2rem,3.2vw,2.8rem)] font-semibold leading-[1.1] tracking-[-0.02em] text-[#f5f8f2] text-balance mb-4">
                We&apos;re here to help.
              </h2>
              <p className="text-[15px] leading-[1.65] text-[#bccab2] max-w-[400px] mb-8">
                Have a question, an order or payment issue, a privacy concern,
                feedback, a partnership note, or an incorrect AI recommendation
                to report? Include the category (and an optional Order ID) in
                your message. Official contact channels will be added here when
                ready.
              </p>

              <div className="space-y-4 text-[14.5px] text-[#d7e2cf]">
                <div className="flex items-start gap-3">
                  <MapPin className="w-4 h-4 text-[#95b87e] mt-1 shrink-0" />
                  <span>Location: [To be added]</span>
                </div>
                <div className="flex items-center gap-3">
                  <Clock className="w-4 h-4 text-[#95b87e] shrink-0" />
                  <span>Availability: [To be added]</span>
                </div>
                <div className="flex items-center gap-3">
                  <Phone className="w-4 h-4 text-[#95b87e] shrink-0" />
                  <span>Phone: [To be added]</span>
                </div>
                <div className="flex items-center gap-3">
                  <Mail className="w-4 h-4 text-[#95b87e] shrink-0" />
                  <span>Email: [To be added]</span>
                </div>
              </div>
            </div>
          </div>

          {/* Right Form Column */}
          <div className="lg:col-span-7">
            <div className="rounded-2xl bg-[#152710] border border-white/[0.08] p-6 sm:p-8">
              {submittedName ? (
                <div className="py-10 text-center flex flex-col items-center">
                  <CheckCircle2 className="w-10 h-10 text-[#92c76f] mb-4" />
                  <h3 className="font-display-serif text-2xl text-[#f5f8f2] mb-2">
                    Note saved locally, {submittedName}
                  </h3>
                  <p className="text-[14.5px] text-[#c2ceb8] max-w-md mb-6">
                    This preview form does not send messages externally yet.
                    Live support channels and policies will be added before
                    publishing.
                  </p>
                  <button
                    type="button"
                    onClick={() => setSubmittedName(null)}
                    className="h-10 px-5 rounded-xl bg-white/10 border border-white/15 text-white text-[14px] font-medium hover:bg-white/15 transition-colors"
                  >
                    Send Another Note
                  </button>
                </div>
              ) : (
                <form onSubmit={handleSubmit} noValidate className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label
                        htmlFor="contact-name"
                        className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                      >
                        Full Name
                      </label>
                      <input
                        id="contact-name"
                        type="text"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Your name"
                        className="w-full h-11 px-3.5 rounded-xl bg-[#0e1f09] border border-white/[0.12] text-[14px] text-[#f4f7f0] placeholder:text-[#7f9273] focus:outline-none focus:border-[#78ab5a]"
                      />
                      {errors.name && (
                        <p className="mt-1 text-[12.5px] text-[#f3a683]">
                          {errors.name}
                        </p>
                      )}
                    </div>

                    <div>
                      <label
                        htmlFor="contact-email"
                        className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                      >
                        Email Address
                      </label>
                      <input
                        id="contact-email"
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="you@example.com"
                        className="w-full h-11 px-3.5 rounded-xl bg-[#0e1f09] border border-white/[0.12] text-[14px] text-[#f4f7f0] placeholder:text-[#7f9273] focus:outline-none focus:border-[#78ab5a]"
                      />
                      {errors.email && (
                        <p className="mt-1 text-[12.5px] text-[#f3a683]">
                          {errors.email}
                        </p>
                      )}
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="contact-message"
                      className="block text-[13px] font-medium text-[#d4dfcc] mb-1.5"
                    >
                      Message
                    </label>
                    <textarea
                      id="contact-message"
                      rows={4}
                      value={message}
                      onChange={(e) => setMessage(e.target.value)}
                      placeholder="Include subject/category (general, order, payment, privacy, feedback, partnership, or incorrect AI recommendation), optional Order ID, and details..."
                      className="w-full px-3.5 py-3 rounded-xl bg-[#0e1f09] border border-white/[0.12] text-[14px] text-[#f4f7f0] placeholder:text-[#7f9273] focus:outline-none focus:border-[#78ab5a] resize-none"
                    />
                    {errors.message && (
                      <p className="mt-1 text-[12.5px] text-[#f3a683]">
                        {errors.message}
                      </p>
                    )}
                  </div>

                  <button
                    type="submit"
                    className="inline-flex items-center justify-center h-11 px-6 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] text-[14px] font-semibold transition-colors"
                  >
                    Send Message
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>

        {/* Quiet Copyright Bar */}
        <div className="pt-7 flex flex-col sm:flex-row items-center justify-between gap-4 text-[13px] text-[#9eb092]">
          <div className="flex items-center gap-3">
            <span className="font-semibold text-[#eef3e9]">Twiggy Genie</span>
            <span aria-hidden="true">·</span>
            <span>Smarter decisions. Better food.</span>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-5">
            {[
              { id: 'home', label: 'Home' },
              { id: 'menu', label: 'Menu' },
              { id: 'about', label: 'About' },
              { id: 'features', label: 'Why Us' },
              { id: 'blog', label: 'Blog' },
              { id: 'faq', label: 'FAQ' },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onNavigate(item.id)}
                className="hover:text-white transition-colors"
              >
                {item.label}
              </button>
            ))}
          </div>

          <span>Genie assists. You decide.</span>
        </div>
      </div>
    </footer>
  );
}
