"""Read native PE metadata without loading or executing the DLL."""
import struct
from pathlib import Path


class Image:
    def __init__(self,path):
        self.data=Path(path).read_bytes()
        self.need(self.data[:2]==b'MZ','not a Windows PE file')
        pe=self.unpack('<I',0x3c)[0]
        self.need(self.data[pe:pe+4]==b'PE\0\0','missing PE header')
        machine,count,_,_,_,opt_length,_=self.unpack('<HHIIIHH',pe+4)
        self.need(machine==0x8664 and 1<=count<=256,'expected Windows x86_64 PE image')
        optional=pe+24
        self.need(0x70<=opt_length<=0x1000 and self.unpack('<H',optional)[0]==0x20b,'expected PE32+ optional header')
        tables=self.unpack('<I',optional+108)[0]
        self.need(tables<=16 and 112+8*tables<=opt_length,'invalid PE data-directory table')
        self.directories=[self.unpack('<II',optional+112+8*i) for i in range(tables)]
        self.sections=[]
        for i in range(count):
            header=optional+opt_length+40*i
            _,virtual,size,offset=self.unpack('<IIII',header+8)
            self.need(offset+size<=len(self.data),'invalid PE section offset')
            self.sections.append((virtual,size,offset))

    @staticmethod
    def need(condition,message):
        if not condition:
            raise ValueError(message)

    def unpack(self,code,at):
        self.need(0<=at<=len(self.data)-struct.calcsize(code),'truncated PE record')
        return struct.unpack_from(code,self.data,at)

    def file_pos(self,address,length):
        hits=[offset+address-virtual for virtual,size,offset in self.sections
              if virtual<=address and address-virtual<=size-length]
        self.need(len(hits)==1,'unmapped or ambiguous PE record')
        return hits[0]

    def name(self,address):
        offset=self.file_pos(address,1)
        end=self.data.find(b'\0',offset,offset+513)
        self.need(offset<end,'missing terminated PE name')
        self.need(self.file_pos(address,end-offset+1)==offset,'PE name crosses its section')
        return self.data[offset:end].decode('ascii')

    def table(self,index):
        return self.directories[index] if index<len(self.directories) else (0,0)

    def exports(self):
        rva,size=self.table(0)
        self.need(size>=40,'missing PE SDK export directory')
        start=self.file_pos(rva,40)
        funcs,number,addresses,names,ordinals=self.unpack('<IIIII',start+20)
        self.need(1<=funcs==number<=4096,'unnamed or excessive PE SDK exports')
        n=self.file_pos(names,number*4)
        a=self.file_pos(addresses,funcs*4)
        o=self.file_pos(ordinals,number*2)
        result=[]
        seen=set()
        for i in range(number):
            ordinal=self.unpack('<H',o+2*i)[0]
            self.need(ordinal<funcs and ordinal not in seen,'invalid or aliased PE export ordinal')
            seen.add(ordinal)
            pointer=self.unpack('<I',a+4*ordinal)[0]
            self.need(pointer and not rva<=pointer<rva+size,'forwarded or null SDK export is forbidden')
            self.file_pos(pointer,1)
            result.append(self.name(self.unpack('<I',n+4*i)[0]))
        self.need(len(set(result))==number,'duplicated PE SDK exports')
        return result

    def imports(self):
        result=[]
        for index,width in ((1,20),(13,32)):
            address,size=self.table(index)
            if not address and not size:
                continue
            self.need(address>0 and width<=size<=width*4096,'invalid PE import directory')
            offset=self.file_pos(address,size)
            terminated=False
            for item in range(size//width):
                row=self.unpack('<'+'I'*(width//4),offset+item*width)
                if not any(row):
                    terminated=True
                    break
                if index==13:
                    self.need(row[0]==1,'unsupported delayed PE import descriptor')
                pointer=row[3] if index==1 else row[1]
                result.append(self.name(pointer))
            self.need(terminated,'missing PE import directory terminator')
        return result


def require_system_dependencies(names):
    import re
    values=[name.lower() for name in names]
    Image.need(0<len(values)<=128 and len(set(values))==len(values),
               'invalid Windows SDK dependency metadata')
    operating_system={'advapi32.dll','bcrypt.dll','kernel32.dll','kernelbase.dll',
                      'ntdll.dll','ole32.dll','shell32.dll','user32.dll','ws2_32.dll'}
    for name in values:
        Image.need(name in operating_system or
                   re.fullmatch(r'api-ms-win-core-[a-z0-9-]+\.dll',name) is not None,
                   f'external Windows SDK dependency: {name}')
    return sorted(values)
