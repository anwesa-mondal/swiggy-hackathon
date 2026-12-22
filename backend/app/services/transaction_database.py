"""PostgREST query subset for legacy group services inside a single PostgreSQL transaction."""
from types import SimpleNamespace
import json
from psycopg import sql
from fastapi.encoders import jsonable_encoder


class TransactionDatabase:
    def __init__(self,db):
        self.db=db

    def table(self,name):
        return Query(self.db,name)


class Query:
    def __init__(self,db,name):
        self.db=db
        self.table=sql.Identifier("public",name)
        self.columns=sql.SQL("*")
        self.filters=[]
        self.values=[]
        self.sort=sql.SQL("")
        self.one=False
        self.op="select"

    def select(self,cols="*"):
        if cols!="*":
            self.columns=sql.SQL(",").join(sql.Identifier(c.strip()) for c in cols.split(","))
        return self

    def eq(self,k,v):
        self.filters.append(sql.SQL("{}=%s").format(sql.Identifier(k)))
        self.values.append(v)
        return self

    def order(self,k,desc=False):
        self.sort=sql.SQL(" order by {} {}").format(sql.Identifier(k),sql.SQL("desc" if desc else "asc"))
        return self

    def maybe_single(self):
        self.one=True
        return self

    def insert(self,payload,**_kwargs):
        self.op,self.payload="insert",payload
        return self

    def upsert(self,payload,on_conflict,**_kwargs):
        self.op,self.payload,self.keys="upsert",payload,on_conflict.split(",")
        return self

    def update(self,payload):
        self.op,self.payload="update",payload
        return self

    def delete(self):
        self.op="delete"
        return self

    def execute(self):
        where=sql.SQL(" where ")+sql.SQL(" and ").join(self.filters) if self.filters else sql.SQL("")
        params=list(self.values)
        if self.op=="select":
            query=sql.SQL("select {} from {}").format(self.columns,self.table)+where+self.sort
        elif self.op=="delete":
            query=sql.SQL("delete from {}").format(self.table)+where+sql.SQL(" returning *")
        else:
            fields=list(self.payload)
            cols=sql.SQL(",").join(map(sql.Identifier,fields))
            vals=list(self.payload.values())
            if self.op=="update":
                pairs=sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in fields)
                query=sql.SQL("update {} set {}").format(self.table,pairs)+where
                params=vals+params
            else:
                query=sql.SQL("insert into {} ({}) values ({})").format(self.table,cols,sql.SQL(",").join(sql.Placeholder() for _ in vals))
                params=vals
                if self.op=="upsert":
                    pairs=sql.SQL(",").join(sql.SQL("{}=excluded.{}").format(sql.Identifier(k),sql.Identifier(k)) for k in fields if k not in self.keys)
                    query+=sql.SQL(" on conflict({}) do update set {}").format(sql.SQL(",").join(map(sql.Identifier,self.keys)),pairs)
            query+=sql.SQL(" returning *")
        rows=jsonable_encoder(self.db.execute(query,params).fetchall())
        return SimpleNamespace(data=(rows[0] if rows else None) if self.one else rows)
