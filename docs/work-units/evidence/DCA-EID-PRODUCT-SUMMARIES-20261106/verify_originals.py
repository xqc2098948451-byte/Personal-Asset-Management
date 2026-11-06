"""Re-extract every preserved original through the production bounded worker."""
from review_all import OUT, review, raw_hash, write_json
from pam.market.fund_announcements import extract_pdf


def main():
    results = []
    for path in sorted(OUT.glob('*.pdf')):
        text = extract_pdf(path.read_bytes())
        path.with_suffix('.txt').write_text(text, encoding='utf-8')
        results.append(dict(path=path.name, body_sha256=raw_hash(path), text_sha256=raw_hash(path.with_suffix('.txt')),
                            worker='pam.market.fund_announcements.extract_pdf', pages=text.count('\f')))
    write_json(OUT/'production-worker-verification.json',dict(documents=len(results),results=results))
    print('PRODUCTION_WORKER_VERIFIED',len(results),flush=True)
    review()


if __name__ == '__main__':
    main()
