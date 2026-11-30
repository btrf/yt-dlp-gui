# Build environment for the Android APK.
#
#   docker build -f android/Dockerfile -t yt-dlp-gui-android .
#   docker run --rm -v "%CD%":/work -w /work yt-dlp-gui-android bash android/build.sh
#
# python-for-android needs a Linux x86_64 host, JDK 17 and the usual autotools
# stack; Ubuntu 22.04 has every package the recipes expect.
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 \
        python3-pip \
        python3-venv \
        openjdk-17-jdk-headless \
        build-essential \
        git \
        zip \
        unzip \
        curl \
        ca-certificates \
        autoconf \
        automake \
        libtool \
        pkg-config \
        zlib1g-dev \
        libncurses5-dev \
        libncursesw5-dev \
        libtinfo5 \
        cmake \
        libffi-dev \
        libssl-dev \
        ccache \
        libltdl-dev \
        rsync \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
