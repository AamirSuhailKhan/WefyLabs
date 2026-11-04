FROM wefylabs-master-api:candidate-input-20261101
USER root
RUN printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d && chmod 755 /usr/sbin/policy-rc.d
RUN apt-get update && apt-get install -y --no-install-recommends clamav-daemon && rm -rf /var/lib/apt/lists/*
COPY clamd.conf /etc/clamav/master-verification.conf
COPY synthetic.ndb /verification-db/synthetic.ndb
RUN chmod 644 /etc/clamav/master-verification.conf /verification-db/synthetic.ndb
USER clamav
HEALTHCHECK NONE
EXPOSE 3310
CMD ["clamd", "--config-file=/etc/clamav/master-verification.conf"]
