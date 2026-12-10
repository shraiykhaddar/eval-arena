# Sandbox for Rust submissions. Includes nightly + miri for UB detection.
# Nothing here touches the host toolchain.
FROM rust:1-slim-bookworm

ENV RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    CARGO_TERM_COLOR=never

RUN rustup toolchain install nightly --component miri --component rust-src \
    && rustup default nightly

# Build the Miri sysroot at image-build time, into a world-readable location.
# Graded runs then execute with --network none and never touch crates.io.
ENV MIRI_SYSROOT=/usr/local/miri-sysroot
RUN cargo miri setup \
    && chmod -R a+rX "$MIRI_SYSROOT" /usr/local/cargo /usr/local/rustup

# Submitted code runs unprivileged.
RUN useradd --create-home --shell /usr/sbin/nologin runner
WORKDIR /work
RUN chown runner:runner /work
USER runner

ENV PATH=/usr/local/cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV CARGO_HOME=/home/runner/.cargo
ENV MIRIFLAGS="-Zmiri-strict-provenance"

ENTRYPOINT ["/bin/sh", "-c"]
