-- Run using psql -X -q -v ON_ERROR_STOP=1 -f snapshot.sql with read-only credentials.
BEGIN READ ONLY;
COPY (
 SELECT * FROM (
 SELECT 'line' AS kind, j.id::text AS ref, l.line_no::text AS num,
 l.debit_amount::text AS debit, l.credit_amount::text AS credit
 FROM coop.journal_entries j FULL JOIN coop.journal_entry_lines l ON j.id=l.journal_entry_id
 UNION ALL
 SELECT 'audit',sequence_number::text,previous_entry_hash,entry_hash,'' FROM coop.audit_log
 ) t ORDER BY kind DESC, length(ref),ref,length(num),num
) TO STDOUT WITH CSV HEADER;
COMMIT;
