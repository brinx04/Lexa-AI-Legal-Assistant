// Built-in samples so a first-time visitor can see Lexa work in one click,
// without hunting for a document of their own. Fictional companies.

export const SAMPLES: { id: string; label: string; reader: string; title: string; text: string }[] = [
  {
    id: "checkout",
    label: "A subscription checkout",
    reader: "I'm signing up for the free trial",
    title: "Sample — StreamPlus checkout",
    text: `StreamPlus Premium — Start your free trial

Your free trial lasts 7 days. After the trial, your membership automatically continues at ₹999/month, charged to your saved payment method, until you cancel.

To avoid being charged, cancel at least 24 hours before the end of your trial from Account > Membership. Cancellations requested through customer support may take up to 3 business days to process.

We may change our subscription plans and prices from time to time. Any price changes will apply to you after notice to you via email.

By tapping Start Free Trial, you agree to our Terms of Use and Privacy Policy, and you consent to us sharing your viewing activity and device identifiers with our advertising partners to personalise offers.

Payments are non-refundable and there are no refunds or credits for partially used periods.`,
  },
  {
    id: "offer",
    label: "A job offer",
    reader: "I'm the candidate receiving this offer",
    title: "Sample — Offer letter",
    text: `OFFER OF EMPLOYMENT

We are pleased to offer you the position of Software Engineer at Northwind Technologies Pvt. Ltd. at an annual CTC of ₹18,00,000.

1. Notice Period
After confirmation, you are required to give three (3) months' written notice to resign. The Company may terminate your employment at any time without notice or payment in lieu of notice.

2. Intellectual Property
All inventions, software, designs and works of authorship conceived or developed by you during the period of your employment, whether or not during working hours and whether or not using Company resources, shall be the sole and exclusive property of the Company.

3. Training Bond
If you leave within 24 months of joining for any reason, you shall pay the Company ₹2,00,000 as liquidated damages.

4. Non-Compete
For a period of two (2) years after leaving the Company, you shall not join or advise any business that competes with the Company anywhere in India.

5. Policies
You agree to abide by the Employee Handbook, as amended by the Company from time to time.`,
  },
  {
    id: "email",
    label: "An HR email",
    reader: "I'm the employee who received this email",
    title: "Sample — Relocation email",
    text: `From: People Team <people@northwind.example>
Subject: Updated relocation terms

Hi Ravi,

As discussed on our call, we're moving you to the Bengaluru office from 1 January. The company will cover relocation costs up to ₹1,50,000.

Please note that if you leave Northwind within 18 months of the move, the relocation amount will be recovered from your final settlement.

Your revised role will also include on-call duties on alternate weekends.

If we don't hear back from you by Friday, we'll take it that you're happy to proceed on these terms.

Thanks,
People Team`,
  },
];
