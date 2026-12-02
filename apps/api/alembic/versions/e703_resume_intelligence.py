"""Add private resume evidence, review and version records. No existing data changed."""
from alembic import op
import sqlalchemy as sa
revision="e703_resume"
down_revision="e702_discovery"
branch_labels=None
depends_on=None

def upgrade():
    # Frozen PostgreSQL DDL: later ORM edits cannot alter this migration.
    op.execute('\nCREATE TABLE resume_documents (\n\tid SERIAL NOT NULL, \n\tprofile_id INTEGER NOT NULL, \n\tkind VARCHAR(30) NOT NULL, \n\tfilename VARCHAR(255) NOT NULL, \n\tstorage_key VARCHAR(100), \n\tsha256 VARCHAR(64) NOT NULL, \n\tmedia_type VARCHAR(100), \n\tbyte_size INTEGER NOT NULL, \n\tstatus VARCHAR(30) NOT NULL, \n\tscan_status VARCHAR(30) NOT NULL, \n\tparsed JSON NOT NULL, \n\toptions JSON NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_resume_document_content UNIQUE (profile_id, sha256, kind), \n\tFOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE\n)\n\n')
    op.execute('CREATE INDEX ix_resume_documents_profile_id ON resume_documents (profile_id)')
    op.execute('\nCREATE TABLE resume_claims (\n\tid SERIAL NOT NULL, \n\tdocument_id INTEGER NOT NULL, \n\tfield VARCHAR(200) NOT NULL, \n\tcategory VARCHAR(80) NOT NULL, \n\tvalue JSON NOT NULL, \n\textracted_value JSON NOT NULL, \n\toriginal_text TEXT NOT NULL, \n\tsource_kind VARCHAR(40) NOT NULL, \n\tsource_identifier VARCHAR(1000) NOT NULL, \n\tpage INTEGER, \n\tconfidence FLOAT NOT NULL, \n\tstatus VARCHAR(30) NOT NULL, \n\tproficiency VARCHAR(30) NOT NULL, \n\tfingerprint VARCHAR(64) NOT NULL, \n\tdetails JSON NOT NULL, \n\tverified_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_resume_claim_evidence UNIQUE (document_id, fingerprint), \n\tCONSTRAINT ck_resume_claim_confidence CHECK (confidence >= 0 AND confidence <= 1), \n\tFOREIGN KEY(document_id) REFERENCES resume_documents (id) ON DELETE CASCADE\n)\n\n')
    op.execute('CREATE INDEX ix_resume_claims_document_id ON resume_claims (document_id)')
    op.execute('CREATE INDEX ix_resume_claims_status ON resume_claims (status)')
    op.execute('\nCREATE TABLE resume_questions (\n\tid SERIAL NOT NULL, \n\tdocument_id INTEGER NOT NULL, \n\tkey VARCHAR(200) NOT NULL, \n\tquestion TEXT NOT NULL, \n\tpriority VARCHAR(10) NOT NULL, \n\tstatus VARCHAR(30) NOT NULL, \n\tanswer TEXT, \n\tclaim_id INTEGER, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tanswered_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_resume_question UNIQUE (document_id, key), \n\tFOREIGN KEY(document_id) REFERENCES resume_documents (id) ON DELETE CASCADE, \n\tFOREIGN KEY(claim_id) REFERENCES resume_claims (id) ON DELETE SET NULL\n)\n\n')
    op.execute('CREATE INDEX ix_resume_questions_document_id ON resume_questions (document_id)')
    op.execute('\nCREATE TABLE resume_versions (\n\tid SERIAL NOT NULL, \n\tdocument_id INTEGER NOT NULL, \n\tparent_id INTEGER, \n\topportunity_id INTEGER, \n\ttemplate VARCHAR(40) NOT NULL, \n\tlabel VARCHAR(150) NOT NULL, \n\tstatus VARCHAR(30) NOT NULL, \n\titems JSON NOT NULL, \n\tchanges JSON NOT NULL, \n\tsection_order JSON NOT NULL, \n\tanalysis JSON NOT NULL, \n\tpreview JSON NOT NULL, \n\tapproved_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(document_id) REFERENCES resume_documents (id) ON DELETE CASCADE, \n\tFOREIGN KEY(parent_id) REFERENCES resume_versions (id) ON DELETE SET NULL, \n\tFOREIGN KEY(opportunity_id) REFERENCES opportunities (id) ON DELETE SET NULL\n)\n\n')
    op.execute('CREATE INDEX ix_resume_versions_document_id ON resume_versions (document_id)')
    op.execute('CREATE INDEX ix_resume_versions_opportunity_id ON resume_versions (opportunity_id)')
    op.execute('\nCREATE TABLE resume_exports (\n\tid SERIAL NOT NULL, \n\tversion_id INTEGER NOT NULL, \n\tformat VARCHAR(10) NOT NULL, \n\tstorage_key VARCHAR(100) NOT NULL, \n\tcontent_hash VARCHAR(64) NOT NULL, \n\tvalidation JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(version_id) REFERENCES resume_versions (id) ON DELETE CASCADE\n)\n\n')
    op.execute('CREATE INDEX ix_resume_exports_version_id ON resume_exports (version_id)')
    op.execute('\nCREATE TABLE resume_audit (\n\tid SERIAL NOT NULL, \n\tprofile_id INTEGER NOT NULL, \n\tdocument_id INTEGER, \n\tevent VARCHAR(60) NOT NULL, \n\tdetails JSON NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, \n\tFOREIGN KEY(document_id) REFERENCES resume_documents (id) ON DELETE SET NULL\n)\n\n')
    op.execute('CREATE INDEX ix_resume_audit_profile_id ON resume_audit (profile_id)')
    op.add_column("applications",sa.Column("resume_version_id",sa.Integer(),nullable=True))
    op.create_foreign_key("fk_application_resume_version","applications","resume_versions",["resume_version_id"],["id"],ondelete="SET NULL")
    op.create_index("ix_applications_resume_version_id","applications",["resume_version_id"])

def downgrade():
    op.drop_index("ix_applications_resume_version_id",table_name="applications")
    op.drop_constraint("fk_application_resume_version","applications",type_="foreignkey")
    op.drop_column("applications","resume_version_id")
    for table in ["resume_audit","resume_exports","resume_versions","resume_questions","resume_claims","resume_documents"]:op.drop_table(table)
