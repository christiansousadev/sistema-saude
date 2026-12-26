FROM restic/restic:0.18.1 AS archive
FROM postgres:16-alpine
COPY --from=archive /usr/bin/restic /usr/local/bin/restic
RUN command -v su-exec || command -v gosu
COPY backup.sh /opt/backup.sh
ENTRYPOINT ["sh", "/opt/backup.sh"]
CMD ["schedule"]
