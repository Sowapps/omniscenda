# Shared application image. Supply the instance settings at runtime.
ARG OS_BASE_IMAGE=ubuntu:26.04
ARG OS_MEDIA_BASE_IMAGE=ubuntu:24.04
FROM ${OS_BASE_IMAGE} AS platform
ENV TZ=Europe/Paris
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        apache2 libapache2-mod-php8.5 php8.5-cli php8.5-intl php8.5-mbstring \
        php8.5-curl php8.5-zip php8.5-xml ca-certificates python3 python3-yaml python3-pil \
        media-types curl git openssh-client \
 && rm -rf /var/lib/apt/lists/* \
 && test ! -e /usr/bin/bwrap \
 && php -r 'exit(PHP_MAJOR_VERSION === 8 && PHP_MINOR_VERSION === 5 && PHP_INT_SIZE === 8 ? 0 : 1);' \
 && python3 -IB -c 'import sqlite3, sys, yaml, PIL; sys.exit(not (sys.version_info >= (3,12) and int(yaml.__version__.split(".")[0]) >= 6 and tuple(map(int,PIL.__version__.split(".")[:2])) >= (10,2)))'

FROM platform AS build
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends composer unzip \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY --chown=www-data:www-data app/ /build/
COPY --chown=www-data:www-data docker/runtime/ /build/docker/
RUN chown www-data:www-data /build
USER www-data
ENV HOME=/tmp
RUN composer install --no-dev --no-plugins --no-scripts --optimize-autoloader --no-interaction \
 && composer check-platform-reqs --no-dev \
 && test -r tests/hosted.py \
 && test -r web/.htaccess && test -r catalogue/knowledges.sha256

# The 26.04 FFmpeg dependency tree pulls in Bubblewrap via glycin-loaders.
FROM ${OS_MEDIA_BASE_IMAGE} AS decoder
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-pil util-linux ffmpeg poppler-utils \
 && rm -rf /var/lib/apt/lists/* \
 && test ! -e /usr/bin/bwrap \
 && python3 -IB -c 'import sqlite3, sys, PIL; sys.exit(not (sys.version_info >= (3,12) and tuple(map(int,PIL.__version__.split(".")[:2])) >= (10,2)))'

FROM decoder AS media
WORKDIR /srv/decoder
COPY --chmod=u=rwX,go=rX app/bin/media_service.py app/bin/media_transport.py app/bin/v1_assets.py \
    app/bin/requests_evidence.py app/bin/v1_composition.py app/bin/v1_core.py app/bin/v1_decisions.py \
    app/bin/v1_drafts.py app/bin/v1_lineage.py app/bin/v1_operations.py ./
RUN python3 -IB -c 'import sys; sys.path.insert(0, "/srv/decoder"); import media_service' \
 && install -d -m 0700 -o www-data -g www-data /run/decoder \
 && touch /run/decoder/.volume /etc/omniscenda-decoder
USER www-data
HEALTHCHECK --interval=30s --timeout=40s --start-period=60s --retries=3 \
    CMD ["python3", "-IB", "media_service.py", "--check"]
ENTRYPOINT ["python3", "-IB", "media_service.py"]

FROM platform AS runtime
WORKDIR /srv/omniscenda/app
COPY --from=build --chown=0:0 --chmod=u=rwX,go=rX /build/ ./
RUN install -d -m 0700 -o www-data -g www-data /srv/data /run/omniscenda-media \
 && touch /srv/data/.volume \
 && install -m 0644 docker/php.ini /etc/php/8.5/apache2/conf.d/90-omniscenda.ini \
 && install -m 0644 docker/php.ini /etc/php/8.5/cli/conf.d/90-omniscenda.ini
ENV OS_PRIVATE_HOME=/srv/data/instance
USER www-data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD ["/bin/sh", "docker/health.sh"]
ENTRYPOINT ["/bin/sh", "docker/start.sh"]
