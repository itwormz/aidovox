FROM debian:bookworm-slim AS build

ARG ASTERISK_VERSION=22.11.0
ARG ASTERISK_SHA256=3bd5ee040509a3d3cd9b1ba9520c18e6ec0a7e7981ca68c457dcd36ba3c54d94

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        build-essential \
        ca-certificates \
        curl \
        libedit-dev \
        libjansson-dev \
        libncurses-dev \
        libsqlite3-dev \
        libssl-dev \
        libxml2-dev \
        pkg-config \
        uuid-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/asterisk
RUN curl --fail --show-error --location \
        "https://downloads.asterisk.org/pub/telephony/asterisk/old-releases/asterisk-${ASTERISK_VERSION}.tar.gz" \
        --output /tmp/asterisk.tar.gz \
    && echo "${ASTERISK_SHA256}  /tmp/asterisk.tar.gz" | sha256sum --check \
    && tar --extract --gzip --file /tmp/asterisk.tar.gz --strip-components=1 \
    && rm /tmp/asterisk.tar.gz \
    && ./configure \
    && make menuselect.makeopts \
    && menuselect/menuselect \
        --disable BUILD_NATIVE \
        --disable-category MENUSELECT_CORE_SOUNDS \
        --disable-category MENUSELECT_MOH \
        --disable-category MENUSELECT_EXTRA_SOUNDS \
        menuselect.makeopts \
    && make -j2 \
    && make install

FROM debian:bookworm-slim AS runtime

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        libbsd0 \
        libcrypt1 \
        libedit2 \
        libicu72 \
        libjansson4 \
        liblzma5 \
        libmd0 \
        libsqlite3-0 \
        libssl3 \
        libstdc++6 \
        libtinfo6 \
        libuuid1 \
        libxml2 \
        zlib1g \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/lib/asterisk /var/log/asterisk /var/run/asterisk /var/spool/asterisk

COPY --from=build /usr/sbin/asterisk /usr/sbin/asterisk
COPY --from=build /usr/lib/libasteriskssl.so* /usr/lib/
COPY --from=build /usr/lib/libasteriskpj.so* /usr/lib/
COPY --from=build /usr/lib/asterisk/modules /usr/lib/asterisk/modules
COPY --from=build /var/lib/asterisk /var/lib/asterisk

COPY asterisk.conf logger.conf modules.conf manager.conf pjsip.conf extensions.conf /etc/asterisk/

COPY --chmod=755 managed-asterisk.sh /usr/local/bin/managed-asterisk

CMD ["asterisk", "-f", "-vvv"]
