SELECT d.tablespace_name tbsname,
       round(d.tablespace_size * (SELECT value FROM v$parameter WHERE name='db_block_size') / 1024 / 1024 / 1024, 2) total_gb,
       round(d.used_space * (SELECT value FROM v$parameter WHERE name='db_block_size') / 1024 / 1024 / 1024, 2) used_gb,
       round((d.tablespace_size - d.used_space) * (SELECT value FROM v$parameter WHERE name='db_block_size') / 1024 / 1024 / 1024, 2) left_gb,
       round(d.used_percent, 2) used_percent,
       (SELECT COUNT(file_name) FROM dba_data_files WHERE tablespace_name = d.tablespace_name) count_file
FROM dba_tablespace_usage_metrics d
{CONDITION}
ORDER BY 2 DESC