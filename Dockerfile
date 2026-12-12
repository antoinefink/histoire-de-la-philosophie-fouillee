FROM debian:trixie-slim AS typesetter
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pil python3-fitz weasyprint qpdf epubcheck default-jre-headless \
    fonts-linuxlibertine fonts-noto-core hyphen-fr \
    && rm -rf /var/lib/apt/lists/*

ARG BOOK=fouillee-1926
COPY tools/*.py tools/*.css tools/reader.html /app/
COPY books/${BOOK}/cover.png books/${BOOK}/pages.json books/${BOOK}/structure.json books/${BOOK}/quality.json /book/
RUN --network=none python3 /app/edition.py \
    && python3 /app/verify.py \
    && java -jar /usr/share/java/epubcheck.jar /out/histoire.epub
RUN --network=none python3 /app/typeset.py && qpdf --check /out/histoire.pdf

FROM scratch AS edition
COPY --from=typesetter /out/histoire.epub /out/histoire.pdf /out/histoire.html /out/histoire.txt /
